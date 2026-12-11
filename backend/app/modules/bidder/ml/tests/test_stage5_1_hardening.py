# Owner: Vishal | Module: Bidder ML (Stage 5.1 Hardening Tests)
"""Focused validation and hardening unit tests covering Phases B-L."""

from __future__ import annotations

import logging
from pathlib import Path
import platform

import numpy as np
import pandas as pd
import pytest
import sklearn

from app.modules.bidder.ml.evaluation import evaluate_temporal_validation
from app.modules.bidder.ml.feature_audit import PRIMARY_MODEL_FEATURES, classify_entity_resolution
from app.modules.bidder.ml.inference import (
    clear_model_cache,
    predict_batch,
    predict_bidder,
)
from app.modules.bidder.ml.isolation_forest import IsolationForestConfig, IsolationForestDetector
from app.modules.bidder.ml.lof import LOFConfig, LOFNoveltyDetector, deduplicate_transformed_matrix
from app.modules.bidder.ml.preprocessing import BidderFeaturePreprocessor
from app.modules.bidder.ml.registry import ModelRegistry, ModelRegistryError
from app.modules.bidder.ml.schemas import ModelMetadata
from app.modules.bidder.ml.statistical_detector import (
    StatisticalAnomalyDetector,
    StatisticalBaselineConfig,
)
from app.modules.bidder.ml.tests.test_stage5_ml import _make_synthetic_bidder_df


def test_lof_deduplication_eliminates_zero_distance_neighbors_and_extremes():
    df = _make_synthetic_bidder_df(120, seed=11)
    # Inject 45 exact duplicate feature rows (more than n_neighbors=15) and 2 near-duplicate rows
    dup_block = pd.concat([df.iloc[[0]].copy() for _ in range(45)], ignore_index=True)
    near_dup = df.iloc[[0]].copy()
    near_dup["total_awarded_value"] = float(near_dup["total_awarded_value"].iloc[0]) + 1.0
    near_dup["avg_contract_value"] = float(near_dup["avg_contract_value"].iloc[0]) + 1.0
    combined = pd.concat([df.iloc[:-3], dup_block, near_dup, df.iloc[-3:]], ignore_index=True)

    prep = BidderFeaturePreprocessor().fit(combined)
    X, _, _ = prep.transform_matrix(combined)

    # Deduplicated fit eliminates zero k-distance neighborhoods and bounds near-duplicate LOF scores
    det_dedup = LOFNoveltyDetector(
        prep.active_features_,
        LOFConfig(n_neighbors=15, deduplicate_reference=True, contamination=0.05, n_jobs=1),
    ).fit(X[:-3])
    assert det_dedup.deduplicated_removed_count_ >= 44
    assert det_dedup.zero_kth_distance_count_ == 0

    scores = det_dedup.score_samples(X)
    assert np.all(np.isfinite(scores))
    assert float(np.max(scores)) < 1e4
    assert float(np.min(scores[-3:])) > float(np.median(scores[:-3]))

    # Deterministic repeated inference
    scores_repeat = det_dedup.score_samples(X)
    assert np.allclose(scores, scores_repeat)


def test_lof_rejects_non_finite_scores(monkeypatch):
    df = _make_synthetic_bidder_df(60)
    prep = BidderFeaturePreprocessor().fit(df)
    X, _, _ = prep.transform_matrix(df)
    det = LOFNoveltyDetector(prep.active_features_, LOFConfig(n_neighbors=10, n_jobs=1)).fit(X)

    monkeypatch.setattr(det.model_, "score_samples", lambda arr: np.array([np.nan] * len(arr)))
    with pytest.raises(RuntimeError, match="non-finite"):
        det.score_samples(X[:5])


def test_identity_classification_edge_cases_and_duplicate_batch_preservation(tmp_path: Path):
    df_id = pd.DataFrame(
        {
            "bidder_entity_key": ["U12345KA2015PTC100001", "ACME INFRA PRIVATE LIMITED", "", None, "NIL", "NIL"],
            "matched_cin": ["u12345ka2015ptc100001", "U99999MH2018PTC111111", "U11111DL2020PTC222222", None, "", None],
        }
    )
    res = classify_entity_resolution(df_id)
    assert res.iloc[0] == "resolved"
    # Candidate CIN on name key must stay needs_review, never resolved
    assert res.iloc[1] == "needs_review"
    assert res.iloc[2] == "needs_review"
    assert res.iloc[3] == "unresolved"
    assert res.iloc[4] == "unresolved"

    # Register a clean detector and confirm duplicate bidder_entity_key rows & empty batches preserve row counts
    clear_model_cache()
    base_df = _make_synthetic_bidder_df(80)
    prep = BidderFeaturePreprocessor().fit(base_df)
    X, _, _ = prep.transform_matrix(base_df)
    det = StatisticalAnomalyDetector(prep.active_features_).fit(X)
    reg = ModelRegistry(tmp_path / "reg")
    meta = ModelMetadata(
        model_name="statistical_baseline",
        model_version="v1.0.0",
        feature_version="v1",
        preprocessing_version=prep.preprocessing_version,
        trained_at="2026-01-01T00:00:00+00:00",
        training_record_count=len(base_df),
        scoring_record_count=len(base_df),
        feature_list=prep.active_features_,
        threshold=det.threshold_,
        python_version=platform.python_version(),
        sklearn_version=sklearn.__version__,
    )
    reg.register_model(model_name="statistical_baseline", model_version="v1.0.0", model_obj=det, preprocessor_obj=prep, metadata=meta)

    empty_out = predict_batch(base_df.iloc[0:0], model_name="statistical_baseline", registry=reg)
    assert len(empty_out) == 0

    dup_batch = pd.concat([base_df.iloc[[0]], base_df.iloc[[0]], base_df.iloc[[1]]], ignore_index=True)
    dup_out = predict_batch(dup_batch, model_name="statistical_baseline", registry=reg)
    assert len(dup_out) == 3
    assert dup_out["bidder_id"].iloc[0] == dup_out["bidder_id"].iloc[1]
    clear_model_cache()


def test_temporal_analysis_filters_placeholders_inverted_future_and_avoids_leakage():
    df = _make_synthetic_bidder_df(160, seed=55)
    # Half pre-cutoff, half post-cutoff, plus 4 invalid/placeholder/inverted/future dates
    df.loc[:79, "first_award_date_iso"] = "2020-01-10"
    df.loc[:79, "last_award_date_iso"] = "2023-06-15"
    df.loc[80:, "first_award_date_iso"] = "2024-07-10"
    df.loc[80:, "last_award_date_iso"] = "2025-05-01"

    df.loc[0, "last_award_date_iso"] = "9999-01-01"      # placeholder future
    df.loc[1, "last_award_date_iso"] = "0002-12-02"      # placeholder ancient
    df.loc[2, "last_award_date_iso"] = "not-a-date"      # invalid string
    df.loc[3, "first_award_date_iso"] = "2025-01-01"
    df.loc[3, "last_award_date_iso"] = "2022-01-01"      # inverted first > last

    res = evaluate_temporal_validation(df, cutoff_iso="2024-06-30T23:59:59+00:00", contamination=0.05)
    assert res["available"] is True
    assert res["analysis_type"] == "retrospective_temporal_distribution_analysis"
    assert res["excluded_implausible_date_rows"] == 4
    assert res["train_rows_sampled"] == 76
    assert res["val_rows_sampled"] == 80


def test_financial_edge_cases_negative_zero_extreme_inf_missing(caplog):
    df = _make_synthetic_bidder_df(80)
    prep = BidderFeaturePreprocessor().fit(df)

    # Probe negative, zero, extreme positive, missing, and inf financial inputs
    probe_df = pd.DataFrame(
        [
            {col: 1.0 for col in PRIMARY_MODEL_FEATURES},
            {col: 0.0 for col in PRIMARY_MODEL_FEATURES},
            {**{col: 1.0 for col in PRIMARY_MODEL_FEATURES}, "total_awarded_value": -500.0, "avg_contract_value": -10.0},
            {**{col: 1.0 for col in PRIMARY_MODEL_FEATURES}, "total_awarded_value": np.inf, "median_contract_value": np.nan},
            {**{col: 1.0 for col in PRIMARY_MODEL_FEATURES}, "total_awarded_value": 1e14, "avg_contract_value": 5e12},
        ]
    )
    with caplog.at_level(logging.WARNING):
        X, missing_cnt, _ = prep.transform_matrix(probe_df)
    assert np.all(np.isfinite(X))
    assert "Clamped 1 negative value(s)" in caplog.text
    assert int(missing_cnt[3]) == 2  # np.inf + np.nan both counted missing


def test_thresholds_attribution_determinism_and_no_probability_language(tmp_path: Path):
    clear_model_cache()
    df = _make_synthetic_bidder_df(100)
    prep = BidderFeaturePreprocessor().fit(df)
    X, _, _ = prep.transform_matrix(df)
    if_det = IsolationForestDetector(
        prep.active_features_,
        IsolationForestConfig(n_estimators=80, max_samples=64, contamination=0.05, n_jobs=1),
    ).fit(X)
    scores = if_det.score_samples(X)
    t_1pct = float(np.percentile(scores, 99.0))
    t_10pct = float(np.percentile(scores, 90.0))
    assert t_1pct >= t_10pct
    assert int(np.sum(scores >= t_10pct)) >= int(np.sum(scores >= t_1pct))

    # Controlled perturbation check: pushing consecutive wins extreme must place it near top attributions
    row = {col: float(prep.medians_[col]) for col in prep.active_features_}
    row["max_consecutive_org_wins"] = 400.0
    row["max_org_award_count"] = 400.0
    x_probe, _, _ = prep.transform_single(row)
    contribs_a = if_det.explain_row_perturbation(x_probe[0], top_n=5)
    contribs_b = if_det.explain_row_perturbation(x_probe[0], top_n=5)
    assert contribs_a == contribs_b
    top_names = [c["feature_name"] for c in contribs_a[:3]]
    assert "max_consecutive_org_wins" in top_names or "max_org_award_count" in top_names
    # Strictly sorted descending by abs delta
    abs_deltas = [abs(c["score_delta_when_centered"]) for c in contribs_a]
    assert abs_deltas == sorted(abs_deltas, reverse=True)

    # Prediction schema check with unknown extra keys + non-probability guarantee
    reg = ModelRegistry(tmp_path / "reg")
    meta = ModelMetadata(
        model_name="isolation_forest",
        model_version="v1.0.0",
        feature_version="v1",
        preprocessing_version=prep.preprocessing_version,
        trained_at="2026-01-01T00:00:00+00:00",
        training_record_count=len(df),
        feature_list=prep.active_features_,
        threshold=if_det.threshold_,
        python_version=platform.python_version(),
        sklearn_version=sklearn.__version__,
    )
    reg.register_model(model_name="isolation_forest", model_version="v1.0.0", model_obj=if_det, preprocessor_obj=prep, metadata=meta)
    row_with_unknown = {**row, "unexpected_future_col": 999.0}
    pred = predict_bidder(row_with_unknown, model_name="isolation_forest", bidder_id="TEST_1", registry=reg)
    assert pred.input_feature_count == len(prep.active_features_)
    assert "NOT proof or probability" in pred.limitation_note
    assert "Non-causal" in pred.attribution_note
    clear_model_cache()


def test_registry_rejects_incompatible_schema_version_or_missing_artifact(tmp_path: Path):
    df = _make_synthetic_bidder_df(60)
    prep = BidderFeaturePreprocessor().fit(df)
    X, _, _ = prep.transform_matrix(df)
    det = StatisticalAnomalyDetector(prep.active_features_).fit(X)
    reg = ModelRegistry(tmp_path / "reg")

    # Schema mismatch between metadata.feature_list and prep.active_features_
    bad_meta = ModelMetadata(
        model_name="statistical_baseline",
        model_version="v1.0.0",
        feature_version="v1",
        preprocessing_version=prep.preprocessing_version,
        trained_at="2026-01-01T00:00:00+00:00",
        training_record_count=len(df),
        feature_list=list(reversed(prep.active_features_)),
        threshold=det.threshold_,
        python_version=platform.python_version(),
        sklearn_version=sklearn.__version__,
    )
    reg.register_model(model_name="statistical_baseline", model_version="v1.0.0", model_obj=det, preprocessor_obj=prep, metadata=bad_meta)
    with pytest.raises(ModelRegistryError, match="Feature schema mismatch"):
        reg.load_artifacts("statistical_baseline", "v1.0.0")

    # Preprocessing version mismatch
    bad_ver_meta = bad_meta.model_copy(
        update={
            "model_version": "v1.0.1",
            "feature_list": list(prep.active_features_),
            "preprocessing_version": "stage5_prep_v99",
        }
    )
    reg.register_model(model_name="statistical_baseline", model_version="v1.0.1", model_obj=det, preprocessor_obj=prep, metadata=bad_ver_meta)
    with pytest.raises(ModelRegistryError, match="Preprocessing version mismatch"):
        reg.load_artifacts("statistical_baseline", "v1.0.1")

    # Missing artifact file
    (tmp_path / "reg" / "statistical_baseline" / "v1.0.1" / "preprocessor.joblib").unlink()
    with pytest.raises(ModelRegistryError, match="Missing artifact"):
        reg.load_artifacts("statistical_baseline", "v1.0.1")
