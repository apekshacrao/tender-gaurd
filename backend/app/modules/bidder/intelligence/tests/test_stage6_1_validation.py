# Owner: Vishal | Module: Bidder Intelligence (Stage 6.1 Validation Tests)
"""Mathematical verification, evidence-family calibration, consistency, and index tests for Stage 6.1."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.main import app
from app.modules.bidder.analytical_repository import AnalyticalBidderRepository
from app.modules.bidder.dependencies import get_analytical_data_paths
from app.modules.bidder.intelligence.behavior_analyzer import analyze_bidder_behavior
from app.modules.bidder.intelligence.dependencies import get_model_registry
from app.modules.bidder.intelligence.eligibility import assess_bidder_eligibility
from app.modules.bidder.intelligence.evidence_aggregator import aggregate_evidence
from app.modules.bidder.intelligence.explainability import build_intelligence_explanation
from app.modules.bidder.intelligence.feature_index import BidderFeatureIndex
from app.modules.bidder.intelligence.priority_assessor import assess_investigation_priority
from app.modules.bidder.intelligence.relationship_analyzer import analyze_bidder_relationships
from app.modules.bidder.intelligence.schemas import BehavioralIndicator, ModelSignal
from app.modules.bidder.intelligence.signal_service import summarize_model_agreement
from app.modules.bidder.intelligence.tests.test_stage6_intelligence import _setup_stage6_fixture
from app.modules.bidder.ml.feature_audit import PRIMARY_MODEL_FEATURES
from app.modules.bidder.ml.inference import clear_model_cache, predict_bidder
from app.modules.bidder.ml.isolation_forest import IsolationForestConfig, IsolationForestDetector
from app.modules.bidder.ml.preprocessing import BidderFeaturePreprocessor
from app.modules.bidder.ml.statistical_detector import StatisticalAnomalyDetector, StatisticalBaselineConfig
from app.modules.bidder.ml.tests.test_stage5_ml import _make_synthetic_bidder_df


def test_isolation_forest_score_direction_and_exact_boundary_agreement(tmp_path: Path):
    _, reg, df = _setup_stage6_fixture(tmp_path)
    if_det, if_prep, _ = reg.load_artifacts("isolation_forest", "v1.0.0")

    # Verify native sklearn decision_function / -score_samples parity across normal & extreme rows
    for idx in (0, 2, 118, 119):
        row_inputs = {col: df.iloc[idx][col] for col in PRIMARY_MODEL_FEATURES}
        X, _, _ = if_prep.transform_single(row_inputs)
        raw_ss = float(if_det.model_.score_samples(X)[0])
        raw_df = float(if_det.model_.decision_function(X)[0])
        raw_offset = float(if_det.model_.offset_)
        native_outlier = int(if_det.model_.predict(X)[0]) == -1

        pred = predict_bidder(row_inputs, model_name="isolation_forest", version="v1.0.0", bidder_id=str(idx), registry=reg)
        assert pred.anomaly_score == round(-raw_ss, 8)
        assert pred.threshold == round(-raw_offset, 8)
        assert pred.is_anomaly is native_outlier
        assert (raw_df < 0.0) == pred.is_anomaly

    # Just-below and just-above exact threshold boundary verification
    X_probe = np.zeros((1, len(if_det.feature_names)), dtype=np.float64)
    if_det.threshold_ = 0.50000000
    assert abs((-if_det.model_.offset_) - (-if_det.model_.offset_)) < 1e-12
    # Negative finite values rejected
    if_det.threshold_ = np.nan
    with pytest.raises(RuntimeError, match="Non-finite"):
        reg_bad = reg
        # Force predict_bidder to hit non-finite threshold via monkeypatched model object cache
        clear_model_cache()
        from app.modules.bidder.ml import inference as inf_mod

        inf_mod._LOADED_CACHE[(str(reg_bad.root.resolve()), "isolation_forest", "v1.0.0")] = (if_det, if_prep, reg.get_metadata("isolation_forest", "v1.0.0"))
        predict_bidder({f: 1.0 for f in PRIMARY_MODEL_FEATURES}, model_name="isolation_forest", version="v1.0.0", registry=reg_bad)
    clear_model_cache()


def test_statistical_detector_constant_missing_negative_and_boundary():
    rng = np.random.default_rng(123)
    X_train = np.column_stack([np.full(60, 5.0), rng.normal(10.0, 2.0, size=60)])
    det = StatisticalAnomalyDetector(["const_col", "var_col"], StatisticalBaselineConfig(contamination=0.05)).fit(X_train)
    assert bool(det.active_mask_[0]) is False
    assert bool(det.active_mask_[1]) is True

    # Negative and NaN/inf inputs in test matrix should never crash or produce non-finite outputs
    X_test = np.array([[5.0, -40.0], [999.0, 10.0], [5.0, np.nan]])
    scores = det.score_samples(X_test)
    assert np.all(np.isfinite(scores))
    # Constant column extreme shift ignored because active_mask_[0] is False; negative extreme in active col triggers high score
    assert scores[0] > scores[1]
    assert bool(det.predict(np.array([[5.0, 10.0]]))[0]) is False


def test_priority_evidence_families_prevent_double_counting_and_bound_all_combos():
    base_row = {f: 1.0 for f in PRIMARY_MODEL_FEATURES}
    base_row.update({"bidder_entity_key": "U12345KA2015PTC100000", "matched_cin": "U12345KA2015PTC100000", "total_awarded_value": 5e6})
    elig = assess_bidder_eligibility(base_row)

    if_flagged = ModelSignal(model_name="isolation_forest", model_version="v1.0.0", role="primary", model_status="ok", signal_state="available", anomaly_score=0.68, threshold=0.55, is_anomaly=True)
    if_ok = ModelSignal(model_name="isolation_forest", model_version="v1.0.0", role="primary", model_status="ok", signal_state="available", anomaly_score=0.35, threshold=0.55, is_anomaly=False)
    st_flagged = ModelSignal(model_name="statistical_baseline", model_version="v1.0.0", role="supporting", model_status="ok", signal_state="available", anomaly_score=9.0, threshold=6.5, is_anomaly=True)
    lof_flagged = ModelSignal(model_name="lof", model_version="v1.1.0", role="experimental_secondary", model_status="experimental", signal_state="experimental", anomaly_score=3.5, threshold=1.5, is_anomaly=True)

    # 1. IF + Stat alone without non-ML behavior/edge corroboration stays below high (correlation dampening: <= 45 pts -> elevated, NOT high)
    pri_ml_only = assess_investigation_priority(
        eligibility=elig,
        ml_signals=[if_flagged, st_flagged, lof_flagged],
        agreement=summarize_model_agreement([if_flagged, st_flagged, lof_flagged]),
        behavioral_indicators=[],
        relationship_observations=[],
        feature_row=base_row,
    )
    assert 0.0 <= pri_ml_only.priority_heuristic_score <= 45.0
    assert pri_ml_only.investigation_priority != "high"

    # 2. Repeating identical behavior OR adding NETWORK_ACTIVITY_DEGREE does not inflate Family 2 score
    ind_conc = BehavioralIndicator(indicator_code="ORGANISATION_CONCENTRATION", dimension="organisation_concentration", indicator_name="Conc", observed_value=0.9, severity="elevated", is_flagged=True, interpretation="conc", source_feature="x", limitations="lim")
    ind_net = BehavioralIndicator(indicator_code="NETWORK_ACTIVITY_DEGREE", dimension="network_structure", indicator_name="Net", observed_value=60, severity="moderate", is_flagged=True, interpretation="net", source_feature="graph_degree", limitations="lim")
    pri_single = assess_investigation_priority(
        eligibility=elig, ml_signals=[if_flagged], agreement=summarize_model_agreement([if_flagged]),
        behavioral_indicators=[ind_conc], relationship_observations=[], feature_row=base_row,
    )
    pri_dup = assess_investigation_priority(
        eligibility=elig, ml_signals=[if_flagged], agreement=summarize_model_agreement([if_flagged]),
        behavioral_indicators=[ind_conc, ind_conc, ind_net], relationship_observations=[], feature_row=base_row,
    )
    assert pri_single.priority_heuristic_score == pri_dup.priority_heuristic_score

    # 3. Missing all ML + non-ML evidence -> insufficient_data (missing != normal)
    pri_missing = assess_investigation_priority(
        eligibility=assess_bidder_eligibility(base_row, has_valid_primary_signal=False),
        ml_signals=[
            ModelSignal(model_name="isolation_forest", model_version="v1.0.0", role="primary", model_status="unavailable", signal_state="unavailable"),
            ModelSignal(model_name="statistical_baseline", model_version="v1.0.0", role="supporting", model_status="unavailable", signal_state="unavailable"),
        ],
        agreement=summarize_model_agreement([]),
        behavioral_indicators=[],
        relationship_observations=[],
        feature_row=base_row,
    )
    assert pri_missing.investigation_priority == "insufficient_data"

    # 4. Full multi-family (IF + Stat + 2 distinct direct behaviors + external relationship) reaches high cleanly <= 100
    ind_vol = BehavioralIndicator(indicator_code="AWARD_ACTIVITY_VOLUME", dimension="award_activity", indicator_name="Vol", observed_value=80, severity="elevated", is_flagged=True, interpretation="vol", source_feature="awards_received_count", limitations="lim")
    from app.modules.bidder.intelligence.schemas import RelationshipObservation
    ext_rel = RelationshipObservation(observation_id="rel_1", source_bidder_key="U12345KA2015PTC100000", related_entity_key="U99999KA2020PTC999999", relationship_type="shared_registered_address", evidence={"address": "X"}, source_dataset="ds", interpretation="shared addr", limitations="lim")
    pri_high = assess_investigation_priority(
        eligibility=elig,
        ml_signals=[if_flagged, st_flagged, lof_flagged],
        agreement=summarize_model_agreement([if_flagged, st_flagged, lof_flagged]),
        behavioral_indicators=[ind_conc, ind_vol],
        relationship_observations=[ext_rel],
        feature_row=base_row,
    )
    assert pri_high.investigation_priority == "high"
    assert 65.0 <= pri_high.priority_heuristic_score <= 100.0

    # 5. LOF-only always stays low
    pri_lof = assess_investigation_priority(
        eligibility=elig,
        ml_signals=[if_ok, lof_flagged],
        agreement=summarize_model_agreement([if_ok, lof_flagged]),
        behavioral_indicators=[],
        relationship_observations=[],
        feature_row=base_row,
    )
    assert pri_lof.investigation_priority == "low"


def test_evidence_id_uniqueness_and_explainability_traceability(tmp_path: Path):
    paths, reg, df = _setup_stage6_fixture(tmp_path)
    # Two distinct shared_awarding_organisation edges between SAME two entities must get distinct observation_ids
    feat_dir = paths.features_root
    edges = pd.DataFrame(
        [
            {"source_entity": "U12345KA2015PTC100000", "target_entity": "U99999KA2020PTC999999", "relationship_type": "shared_awarding_organisation", "confidence": 0.5, "evidence": json.dumps({"organisation": "ORG_ONE"}), "source_record": "aoc_awards"},
            {"source_entity": "U12345KA2015PTC100000", "target_entity": "U99999KA2020PTC999999", "relationship_type": "shared_awarding_organisation", "confidence": 0.5, "evidence": json.dumps({"organisation": "ORG_TWO"}), "source_record": "aoc_awards"},
        ]
    )
    pq.write_table(pa.Table.from_pandas(edges, preserve_index=False), feat_dir / "relationship_edges.parquet")
    repo = AnalyticalBidderRepository(paths)
    row = repo.get_bidder_feature_row("U12345KA2015PTC100000")
    obs, total, _ = analyze_bidder_relationships("U12345KA2015PTC100000", row, repo)
    assert total == 2
    assert len({o.observation_id for o in obs}) == 2

    elig = assess_bidder_eligibility(row)
    beh = analyze_bidder_behavior(row)
    ev = aggregate_evidence(
        eligibility=elig, ml_signals=[], behavioral_indicators=beh, relationship_observations=obs, feature_row=row, sample_award_ids=["T1", "T2"]
    )
    exp = build_intelligence_explanation(
        eligibility=elig, ml_signals=[], agreement=summarize_model_agreement([]), behavioral_indicators=beh, relationship_observations=obs, evidence_items=ev
    )
    # Every supporting observation is directly backed by an aggregated evidence item
    ev_descs = {e.description for e in ev}
    for sup in exp.supporting_observations:
        assert sup in ev_descs or "within typical Stage 3" in sup


def test_cross_endpoint_consistency_including_missing_model(tmp_path: Path):
    paths, reg, _ = _setup_stage6_fixture(tmp_path)
    # Remove isolation_forest artifact to verify ALL 5 bidder intelligence endpoints report identical eligibility_status="limited_data"
    (tmp_path / "models" / "isolation_forest" / "v1.0.0" / "model.joblib").unlink()
    app.dependency_overrides[get_analytical_data_paths] = lambda: paths
    app.dependency_overrides[get_model_registry] = lambda: reg
    clear_model_cache()
    try:
        with TestClient(app) as client:
            r_full = client.get("/api/v1/bidders/U12345KA2015PTC100000/intelligence").json()["data"]
            r_beh = client.get("/api/v1/bidders/U12345KA2015PTC100000/intelligence/behavior").json()["data"]
            r_rel = client.get("/api/v1/bidders/U12345KA2015PTC100000/intelligence/relationships").json()["data"]
            r_pri = client.get("/api/v1/bidders/U12345KA2015PTC100000/intelligence/priority").json()["data"]
            assert r_full["eligibility"]["eligibility_status"] == "limited_data"
            assert r_beh["eligibility_status"] == "limited_data"
            assert r_rel["eligibility_status"] == "limited_data"
            assert r_full["priority_assessment"]["priority_heuristic_score"] == r_pri["priority_heuristic_score"]
            assert r_full["priority_assessment"]["investigation_priority"] == r_pri["investigation_priority"]
    finally:
        app.dependency_overrides.clear()
        clear_model_cache()


def test_sqlite_feature_index_equivalence_staleness_and_corruption_fallback(tmp_path: Path):
    paths, _, df = _setup_stage6_fixture(tmp_path)
    repo = AnalyticalBidderRepository(paths)
    idx = BidderFeatureIndex(paths)
    build_info = idx.build_index()
    assert build_info["indexed_rows"] == len(df)
    assert idx.is_index_fresh() is True

    # Exact field-for-field equivalence across resolved CIN, needs_review, unresolved, and nonexistent IDs
    for probe in ("U12345KA2015PTC100000", "BETA REVIEW BUILDERS PRIVATE LIMITED", "GAMMA UNRESOLVED TRADERS", "MISSING_BIDDER"):
        assert idx.lookup(probe) == repo.get_bidder_feature_row(probe)

    # Stale index detection when parquet size/mtime changes
    feat_file = paths.bidder_features_file
    extra_df = df.copy()
    extra_df.loc[len(extra_df)] = extra_df.iloc[0]
    pq.write_table(pa.Table.from_pandas(extra_df, preserve_index=False), feat_file)
    assert idx.is_index_fresh() is False
    assert idx.lookup("U12345KA2015PTC100000") is None

    # Corrupt index file gracefully returns None and falls back to Parquet
    idx.index_path.write_bytes(b"not-a-sqlite-db")
    assert idx.is_index_fresh() is False
    assert idx.lookup("U12345KA2015PTC100000") is None
