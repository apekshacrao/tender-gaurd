# Owner: Vishal | Module: Bidder ML (Stage 5 Tests)
"""Synthetic-fixture unit tests for the Stage 5 Bidder ML pipeline."""

from __future__ import annotations

from pathlib import Path

import platform

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import sklearn

from app.modules.bidder.ml.evaluation import (
    compare_models,
    evaluate_contamination_sensitivity,
    evaluate_feature_ablation,
    evaluate_seed_stability,
    run_full_evaluation,
    run_synthetic_anomaly_checks,
    summarize_score_distribution,
)
from app.modules.bidder.ml.feature_audit import (
    PRIMARY_MODEL_FEATURES,
    classify_entity_resolution,
)
from app.modules.bidder.ml.inference import (
    clear_model_cache,
    get_model_metadata,
    list_available_models,
    load_model,
    predict_batch,
    predict_bidder,
)
from app.modules.bidder.ml.isolation_forest import IsolationForestConfig, IsolationForestDetector
from app.modules.bidder.ml.lof import LOFConfig, LOFNoveltyDetector
from app.modules.bidder.ml.preprocessing import BidderFeaturePreprocessor, stratified_bidder_sample
from app.modules.bidder.ml.registry import ModelRegistry, ModelRegistryError
from app.modules.bidder.ml.schemas import BidderAnomalyPrediction, ModelMetadata
from app.modules.bidder.ml.statistical_detector import (
    StatisticalAnomalyDetector,
    StatisticalBaselineConfig,
)
from app.modules.bidder.ml.training import run_stage5_training_pipeline


def _make_synthetic_bidder_df(n_rows: int = 120, seed: int = 42) -> pd.DataFrame:
    """Create a realistic synthetic bidder_features DataFrame matching the 27-column schema."""
    rng = np.random.default_rng(seed)
    awards = rng.integers(1, 8, size=n_rows)
    tenders = awards + rng.integers(0, 3, size=n_rows)
    orgs = np.minimum(awards, rng.integers(1, 5, size=n_rows))
    cats = np.minimum(awards, rng.integers(1, 4, size=n_rows))
    avg_val = rng.lognormal(mean=12.0, sigma=0.7, size=n_rows)
    total_val = awards * avg_val
    med_val = avg_val * rng.uniform(0.85, 1.05, size=n_rows)
    max_org_cnt = np.maximum(1, awards // np.maximum(1, orgs))
    top_share = np.clip(max_org_cnt / awards, 0.1, 1.0)
    consec = np.minimum(awards, rng.integers(1, 4, size=n_rows))
    rot_partners = rng.integers(0, 4, size=n_rows)
    deg = rng.integers(1, 15, size=n_rows)
    w_deg = deg * rng.uniform(1.0, 2.5, size=n_rows)
    comp_sz = rng.integers(2, 40, size=n_rows)

    keys = []
    cins = []
    for i in range(n_rows):
        if i % 5 == 0:
            cin = f"U12345KA2015PTC{100000 + i:06d}"
            keys.append(cin)
            cins.append(cin)
        elif i % 5 == 1:
            keys.append(f"NAME::SYNTH_CORP_{i}")
            cins.append(f"L54321MH2018PLC{200000 + i:06d}")
        else:
            keys.append(f"NAME::UNRESOLVED_VENDOR_{i}")
            cins.append(None)

    df = pd.DataFrame(
        {
            "bidder_entity_key": keys,
            "matched_cin": cins,
            "bidder_display_name": [f"Synthetic Bidder {i}" for i in range(n_rows)],
            "awards_received_count": awards.astype(float),
            "observed_tenders_count": tenders.astype(float),
            "unique_organisations_count": orgs.astype(float),
            "unique_categories_count": cats.astype(float),
            "total_awarded_value": total_val.astype(float),
            "avg_contract_value": avg_val.astype(float),
            "median_contract_value": med_val.astype(float),
            "max_org_award_count": max_org_cnt.astype(float),
            "top_org_award_share": top_share.astype(float),
            "max_consecutive_org_wins": consec.astype(float),
            "org_rotation_partner_count": rot_partners.astype(float),
            "single_bidder_awards": rng.integers(0, 2, size=n_rows).astype(float),
            "low_bid_count_awards": rng.integers(0, 2, size=n_rows).astype(float),
            "low_bid_count_share": rng.uniform(0.0, 1.0, size=n_rows),
            "recent_awards_count": np.zeros(n_rows, dtype=float),
            "first_award_date_iso": [f"2021-{(i % 12) + 1:02d}-10" for i in range(n_rows)],
            "last_award_date_iso": [f"2024-{(i % 12) + 1:02d}-15" if i % 2 == 0 else "2022-05-01" for i in range(n_rows)],
            "historical_award_rate": [None] * n_rows,
            "source_record_count": awards.astype(float),
            "graph_degree": deg.astype(float),
            "graph_weighted_degree": w_deg.astype(float),
            "graph_degree_centrality": deg.astype(float) / 100.0,
            "graph_community_id": rng.integers(0, 5, size=n_rows).astype(float),
            "connected_component_size": comp_sz.astype(float),
        }
    )

    # Inject 3 unmistakable extreme synthetic outliers at the tail
    for idx in (-1, -2, -3):
        df.loc[df.index[idx], "awards_received_count"] = 450.0
        df.loc[df.index[idx], "observed_tenders_count"] = 500.0
        df.loc[df.index[idx], "total_awarded_value"] = 1.0e12
        df.loc[df.index[idx], "avg_contract_value"] = 2.5e9
        df.loc[df.index[idx], "max_org_award_count"] = 300.0
        df.loc[df.index[idx], "max_consecutive_org_wins"] = 120.0
        df.loc[df.index[idx], "graph_degree"] = 400.0
    return df


def test_entity_resolution_classification_distinguishes_all_buckets():
    df = _make_synthetic_bidder_df(15)
    status = classify_entity_resolution(df)
    assert set(status.unique()) == {"resolved", "needs_review", "unresolved"}


def test_preprocessing_handles_missing_inf_constant_and_column_order():
    df = _make_synthetic_bidder_df(60)
    # Inject a constant feature and inf/nan anomalies
    df["org_rotation_partner_count"] = 0.0
    df.loc[0, "total_awarded_value"] = np.inf
    df.loc[1, "avg_contract_value"] = np.nan

    prep = BidderFeaturePreprocessor(feature_names=PRIMARY_MODEL_FEATURES).fit(df)
    assert "org_rotation_partner_count" in prep.dropped_constant_features_
    assert "org_rotation_partner_count" not in prep.active_features_

    X_a, missing_a, _ = prep.transform_matrix(df)
    # Reverse column order — output matrix must stay identical
    df_shuffled = df[list(reversed(df.columns))]
    X_b, missing_b, _ = prep.transform_matrix(df_shuffled)

    assert np.all(np.isfinite(X_a))
    assert np.allclose(X_a, X_b)
    assert missing_a[0] >= 1
    assert missing_b[1] >= 1

    # Single-row transform tracks missing count accurately
    row_dict = {f: float(df.iloc[5][f]) for f in prep.active_features_}
    row_dict["avg_contract_value"] = None
    x_single, miss_single, _ = prep.transform_single(row_dict)
    assert x_single.shape == (1, len(prep.active_features_))
    assert miss_single == 1


def test_statistical_detector_handles_zero_mad_and_scores_outliers_higher():
    # Feature 0 has median=1.0 and MAD=0.0, but non-zero IQR (31% values=3.0); Feature 1 varies normally
    rng = np.random.default_rng(7)
    X_normal = np.column_stack([np.ones(80), rng.normal(0.0, 1.0, size=80)])
    X_normal[:25, 0] = 3.0  # MAD=0, IQR=2.0 -> falls back cleanly to IQR/1.349
    det = StatisticalAnomalyDetector(
        feature_names=["f_sparse", "f_dense"],
        config=StatisticalBaselineConfig(contamination=0.05),
    ).fit(X_normal)

    assert det.mads_[0] == 0.0
    assert det.scales_[0] > 0.0
    X_outlier = np.array([[50.0, 25.0]])
    scores_norm = det.score_samples(X_normal)
    score_out = det.score_samples(X_outlier)[0]
    assert score_out > float(np.max(scores_norm))
    assert det.predict(X_outlier)[0] == 1
    assert len(det.explain_row(X_outlier[0])) == 2


def test_isolation_forest_score_orientation_reproducibility_and_explainability():
    df = _make_synthetic_bidder_df(120)
    prep = BidderFeaturePreprocessor().fit(df)
    X, _, _ = prep.transform_matrix(df)

    cfg = IsolationForestConfig(n_estimators=100, max_samples=64, contamination=0.05, random_state=42, n_jobs=1)
    det_a = IsolationForestDetector(prep.active_features_, cfg).fit(X)
    det_b = IsolationForestDetector(prep.active_features_, cfg).fit(X)

    scores_a = det_a.score_samples(X)
    scores_b = det_b.score_samples(X)
    assert np.allclose(scores_a, scores_b)
    # Extreme synthetic outliers placed at last 3 rows must outscore median bidder
    assert float(np.min(scores_a[-3:])) > float(np.median(scores_a[:-3]))

    contribs = det_a.explain_row_perturbation(X[-1], top_n=3)
    assert len(contribs) == 3
    assert all("feature_name" in c and "score_delta_when_centered" in c for c in contribs)


def test_lof_novelty_detector_scores_outliers_and_respects_sample_cap():
    df = _make_synthetic_bidder_df(120)
    prep = BidderFeaturePreprocessor().fit(df)
    df_ref = stratified_bidder_sample(df.iloc[:-3], n_samples=80, random_state=42)
    X_train, _, _ = prep.transform_matrix(df_ref)
    X_outliers, _, _ = prep.transform_matrix(df.iloc[-3:])

    cfg = LOFConfig(n_neighbors=20, max_train_samples=80, batch_size=25, contamination=0.05, n_jobs=1)
    det = LOFNoveltyDetector(prep.active_features_, cfg).fit(X_train)

    assert det.train_sample_count_ == 80
    normal_scores = det.score_samples(X_train)
    outlier_scores = det.score_samples(X_outliers)
    assert float(np.min(outlier_scores)) > float(np.median(normal_scores))
    assert len(det.explain_row_perturbation(X_outliers[0], top_n=3)) == 3


def test_evaluation_framework_runs_and_writes_reports(tmp_path: Path):
    df = _make_synthetic_bidder_df(100)
    prep = BidderFeaturePreprocessor().fit(df)
    X, _, _ = prep.transform_matrix(df)

    if_det = IsolationForestDetector(
        prep.active_features_,
        IsolationForestConfig(n_estimators=60, max_samples=64, contamination=0.05, n_jobs=1),
    ).fit(X)
    lof_det = LOFNoveltyDetector(
        prep.active_features_,
        LOFConfig(n_neighbors=15, max_train_samples=80, batch_size=40, contamination=0.05, n_jobs=1),
    ).fit(X)
    stat_det = StatisticalAnomalyDetector(
        prep.active_features_,
        StatisticalBaselineConfig(contamination=0.05),
    ).fit(X)

    if_s = if_det.score_samples(X)
    lof_s = lof_det.score_samples(X)
    st_s = stat_det.score_samples(X)

    md_path = tmp_path / "eval.md"
    json_path = tmp_path / "eval.json"
    report = run_full_evaluation(
        df=df,
        preprocessor=prep,
        X_full=X,
        if_detector=if_det,
        if_scores=if_s,
        lof_detector=lof_det,
        lof_scores=lof_s,
        stat_detector=stat_det,
        stat_scores=st_s,
        output_md_path=md_path,
        output_json_path=json_path,
        eval_sample_size=80,
    )

    assert md_path.exists() and json_path.exists()
    assert report["score_distributions"]["isolation_forest"]["count"] == 100
    assert report["contamination_sensitivity"]["isolation_forest"]["0.05"]["distribution"]["flagged_count"] >= (
        report["contamination_sensitivity"]["isolation_forest"]["0.01"]["distribution"]["flagged_count"]
    )
    assert "seed_stability" in report and len(report["seed_stability"]["comparisons"]) == 2
    assert "feature_ablation" in report and "groups" in report["feature_ablation"]
    checks = report["synthetic_anomaly_checks"]["directional_checks"]
    assert checks["iforest_multi_outlier_higher_than_median"] is True
    assert checks["lof_multi_outlier_higher_than_median"] is True
    assert checks["stat_multi_outlier_higher_than_median"] is True
    assert "pairwise" in report["cross_model_comparison"]


def test_registry_versioning_checksum_integrity_and_missing_errors(tmp_path: Path):
    df = _make_synthetic_bidder_df(80)
    prep = BidderFeaturePreprocessor().fit(df)
    X, _, _ = prep.transform_matrix(df)
    det = StatisticalAnomalyDetector(prep.active_features_).fit(X)

    reg = ModelRegistry(tmp_path / "models")
    meta = ModelMetadata(
        model_name="statistical_baseline",
        model_version="v1.0.0",
        feature_version="v1",
        preprocessing_version=prep.preprocessing_version,
        trained_at="2026-01-01T00:00:00+00:00",
        training_record_count=len(df),
        scoring_record_count=len(df),
        entity_resolution_coverage={"resolved": 16, "needs_review": 16, "unresolved": 48},
        feature_list=prep.active_features_,
        excluded_features=["historical_award_rate"],
        hyperparameters={"contamination": 0.03},
        random_seed=42,
        threshold=det.threshold_,
        evaluation_metrics={"flagged_pct": 3.0},
        python_version=platform.python_version(),
        sklearn_version=sklearn.__version__,
        limitations=["test note"],
    )
    reg.register_model(
        model_name="statistical_baseline",
        model_version="v1.0.0",
        model_obj=det,
        preprocessor_obj=prep,
        metadata=meta,
        set_active=True,
    )

    # Immutable duplicate write must fail unless allow_overwrite=True
    with pytest.raises(ModelRegistryError):
        reg.register_model(
            model_name="statistical_baseline",
            model_version="v1.0.0",
            model_obj=det,
            preprocessor_obj=prep,
            metadata=meta,
        )

    loaded_det, loaded_prep, loaded_meta = reg.load_artifacts("statistical_baseline")
    assert loaded_meta.model_version == "v1.0.0"
    assert np.allclose(det.score_samples(X), loaded_det.score_samples(X))
    assert loaded_prep.active_features_ == prep.active_features_

    # Missing model raises clear ModelRegistryError
    with pytest.raises(ModelRegistryError):
        reg.load_artifacts("nonexistent_model")

    # Corrupt model artifact must fail checksum verification
    artifact = tmp_path / "models" / "statistical_baseline" / "v1.0.0" / "model.joblib"
    artifact.write_bytes(b"corrupted-bytes")
    with pytest.raises(ModelRegistryError, match="Checksum verification failed"):
        reg.load_artifacts("statistical_baseline", "v1.0.0")


def test_end_to_end_mini_training_and_inference_interface(tmp_path: Path):
    clear_model_cache()
    df = _make_synthetic_bidder_df(120)
    feat_path = tmp_path / "bidder_features.parquet"
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), feat_path)

    stage5_dir = tmp_path / "ml_stage5"
    reg_root = tmp_path / "registry"

    result = run_stage5_training_pipeline(
        feature_path=feat_path,
        feature_version="v1_test",
        model_version="v0.1.0",
        stage5_dir=stage5_dir,
        registry_root=reg_root,
        contamination=0.05,
        lof_train_sample_size=80,
        eval_sample_size=100,
    )

    run_record = result["run_record"]
    assert set(run_record["models"].keys()) == {"isolation_forest", "lof", "statistical_baseline"}
    assert (stage5_dir / "runs" / f"{run_record['run_id']}.json").exists()
    assert (stage5_dir / "feature_audit_report.md").exists()
    assert (stage5_dir / "model_evaluation_report.md").exists()

    reg = ModelRegistry(reg_root)
    avail = list_available_models(registry=reg)
    assert set(avail["models"].keys()) == {"isolation_forest", "lof", "statistical_baseline"}

    meta = get_model_metadata("isolation_forest", registry=reg)
    assert meta.training_record_count == 120
    assert meta.score_convention == "higher_means_more_anomalous"

    # Single-bidder deterministic inference across repeated calls
    sample_row = {f: float(df.iloc[-1][f]) for f in PRIMARY_MODEL_FEATURES}
    pred1 = predict_bidder(
        sample_row,
        model_name="isolation_forest",
        entity_resolution_status="resolved",
        bidder_id=str(df.iloc[-1]["bidder_entity_key"]),
        registry=reg,
    )
    pred2 = predict_bidder(
        sample_row,
        model_name="isolation_forest",
        entity_resolution_status="resolved",
        bidder_id=str(df.iloc[-1]["bidder_entity_key"]),
        registry=reg,
    )
    assert isinstance(pred1, BidderAnomalyPrediction)
    assert pred1.anomaly_score == pred2.anomaly_score
    assert pred1.is_anomaly is True
    assert "NOT proof" in pred1.limitation_note

    # Batch scoring interface
    batch_df = predict_batch(df, model_name="lof", registry=reg, batch_size=50)
    assert len(batch_df) == 120
    assert {"bidder_id", "entity_resolution_status", "anomaly_score", "is_anomaly"}.issubset(batch_df.columns)
    clear_model_cache()
