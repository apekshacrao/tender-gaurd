# Owner: Vishal | Module: Bidder Intelligence (Stage 6 Tests)
"""Comprehensive unit and API integration tests for the Stage 6 Bidder Intelligence Engine."""

from __future__ import annotations

import json
from pathlib import Path
import platform

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import sklearn

from app.main import app
from app.modules.bidder.dependencies import get_analytical_data_paths
from app.modules.bidder.intelligence.behavior_analyzer import analyze_bidder_behavior
from app.modules.bidder.intelligence.dependencies import get_model_registry
from app.modules.bidder.intelligence.eligibility import assess_bidder_eligibility, classify_placeholder_key
from app.modules.bidder.intelligence.evidence_aggregator import aggregate_evidence
from app.modules.bidder.intelligence.explainability import build_intelligence_explanation
from app.modules.bidder.intelligence.priority_assessor import assess_investigation_priority
from app.modules.bidder.intelligence.relationship_analyzer import analyze_bidder_relationships
from app.modules.bidder.intelligence.schemas import ModelSignal
from app.modules.bidder.intelligence.signal_service import (
    ForbiddenModelVersionError,
    ValidatedMLSignalService,
    summarize_model_agreement,
)
from app.modules.bidder.ml.feature_audit import PRIMARY_MODEL_FEATURES
from app.modules.bidder.ml.inference import clear_model_cache
from app.modules.bidder.ml.isolation_forest import IsolationForestConfig, IsolationForestDetector
from app.modules.bidder.ml.lof import LOFConfig, LOFNoveltyDetector
from app.modules.bidder.ml.preprocessing import BidderFeaturePreprocessor
from app.modules.bidder.ml.registry import ModelRegistry
from app.modules.bidder.ml.schemas import ModelMetadata
from app.modules.bidder.ml.statistical_detector import StatisticalAnomalyDetector, StatisticalBaselineConfig
from app.modules.bidder.ml.tests.test_stage5_ml import _make_synthetic_bidder_df
from app.modules.bidder.analytical_repository import AnalyticalBidderRepository
from app.modules.procurement.parquet_store import AnalyticalDataPaths


def _setup_stage6_fixture(tmp_path: Path, *, register_lof_v110: bool = True) -> tuple[AnalyticalDataPaths, ModelRegistry, pd.DataFrame]:
    """Build an isolated synthetic Stage 3 Parquet store and registered Stage 5.1 model bundle."""
    clear_model_cache()
    df = _make_synthetic_bidder_df(120, seed=77)
    # Assign recognizable test rows for each Stage 6 scenario
    df.loc[0, "bidder_entity_key"] = "U12345KA2015PTC100000"
    df.loc[0, "matched_cin"] = "U12345KA2015PTC100000"
    df.loc[0, "bidder_display_name"] = "ALPHA VERIFIED INFRA PVT LTD"
    df.loc[0, "awards_received_count"] = 2.0
    df.loc[0, "total_awarded_value"] = 2000000.0
    df.loc[0, "avg_contract_value"] = 1000000.0

    df.loc[1, "bidder_entity_key"] = "BETA REVIEW BUILDERS PRIVATE LIMITED"
    df.loc[1, "matched_cin"] = "U54321MH2018PLC200001"
    df.loc[1, "bidder_display_name"] = "BETA REVIEW BUILDERS PVT LTD"

    df.loc[2, "bidder_entity_key"] = "GAMMA UNRESOLVED TRADERS"
    df.loc[2, "matched_cin"] = None
    df.loc[2, "bidder_display_name"] = "Gamma Unresolved Traders"

    df.loc[3, "bidder_entity_key"] = "NIL"
    df.loc[3, "matched_cin"] = None
    df.loc[3, "bidder_display_name"] = "NIL"
    df.loc[3, "awards_received_count"] = 140.0
    df.loc[3, "total_awarded_value"] = 500000000.0

    # High-concentration zero-value profile
    df.loc[4, "bidder_entity_key"] = "DELTA ZERO PORTAL FIRM"
    df.loc[4, "matched_cin"] = None
    df.loc[4, "awards_received_count"] = 2.0
    df.loc[4, "total_awarded_value"] = 0.0
    df.loc[4, "avg_contract_value"] = 0.0
    df.loc[4, "median_contract_value"] = 0.0

    # Extreme corroborated resolved outlier at last row
    df.loc[119, "bidder_entity_key"] = "U99999KA2020PTC999999"
    df.loc[119, "matched_cin"] = "U99999KA2020PTC999999"
    df.loc[119, "bidder_display_name"] = "OMEGA EXTREME OUTLIER LTD"
    df.loc[119, "org_rotation_partner_count"] = 40.0

    data_root = tmp_path / "data"
    feat_dir = data_root / "features" / "tenders_aoc" / "v1"
    feat_dir.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), feat_dir / "bidder_features.parquet")

    # Relationship edges for row 0 & row 119
    edges = pd.DataFrame(
        [
            {
                "source_entity": "U99999KA2020PTC999999",
                "target_entity": "U12345KA2015PTC100000",
                "relationship_type": "shared_registered_address",
                "confidence": 0.75,
                "evidence": json.dumps({"address": "12 MG ROAD BENGALURU"}),
                "source_record": "registered_companies",
            },
            {
                "source_entity": "U99999KA2020PTC999999",
                "target_entity": "NIL",
                "relationship_type": "shared_awarding_organisation",
                "confidence": 0.50,
                "evidence": json.dumps({"organisation": "STATE PWD"}),
                "source_record": "aoc_awards",
            },
        ]
    )
    pq.write_table(pa.Table.from_pandas(edges, preserve_index=False), feat_dir / "relationship_edges.parquet")

    # Train lightweight models on synthetic fixture
    prep = BidderFeaturePreprocessor().fit(df)
    X, _, _ = prep.transform_matrix(df)

    if_det = IsolationForestDetector(
        prep.active_features_,
        IsolationForestConfig(n_estimators=60, max_samples=64, contamination=0.05, n_jobs=1),
    ).fit(X)
    st_det = StatisticalAnomalyDetector(
        prep.active_features_,
        StatisticalBaselineConfig(contamination=0.05),
    ).fit(X)
    lof_det = LOFNoveltyDetector(
        prep.active_features_,
        LOFConfig(n_neighbors=15, contamination=0.05, deduplicate_reference=True, n_jobs=1),
    ).fit(X)

    reg = ModelRegistry(tmp_path / "models")
    common = dict(
        feature_version="v1",
        preprocessing_version=prep.preprocessing_version,
        trained_at="2026-12-11T00:00:00+00:00",
        training_record_count=len(df),
        scoring_record_count=len(df),
        feature_list=list(prep.active_features_),
        python_version=platform.python_version(),
        sklearn_version=sklearn.__version__,
    )
    reg.register_model(
        model_name="isolation_forest",
        model_version="v1.0.0",
        model_obj=if_det,
        preprocessor_obj=prep,
        metadata=ModelMetadata(model_name="isolation_forest", model_version="v1.0.0", threshold=if_det.threshold_, **common),
    )
    reg.register_model(
        model_name="statistical_baseline",
        model_version="v1.0.0",
        model_obj=st_det,
        preprocessor_obj=prep,
        metadata=ModelMetadata(model_name="statistical_baseline", model_version="v1.0.0", threshold=st_det.threshold_, **common),
    )
    if register_lof_v110:
        reg.register_model(
            model_name="lof",
            model_version="v1.1.0",
            model_obj=lof_det,
            preprocessor_obj=prep,
            metadata=ModelMetadata(
                model_name="lof",
                model_version="v1.1.0",
                model_status="experimental_complementary_local_density",
                threshold=lof_det.threshold_,
                **common,
            ),
        )
    # Register legacy forbidden v1.0.0 to verify Stage 6 blocks it
    reg.register_model(
        model_name="lof",
        model_version="v1.0.0",
        model_obj=lof_det,
        preprocessor_obj=prep,
        metadata=ModelMetadata(model_name="lof", model_version="v1.0.0", model_status="restricted", threshold=lof_det.threshold_, **common),
        set_active=False,
    )

    paths = AnalyticalDataPaths(data_root=data_root, feature_version="v1")
    return paths, reg, df


def test_eligibility_handles_resolved_needs_review_unresolved_placeholder_and_missing():
    base_feats = {f: 1.0 for f in PRIMARY_MODEL_FEATURES}

    res_elig = assess_bidder_eligibility({"bidder_entity_key": "U12345KA2015PTC100000", "matched_cin": "u12345ka2015ptc100000", **base_feats})
    assert res_elig.eligibility_status == "eligible"
    assert res_elig.is_verified_cin_entity is True
    assert res_elig.can_attribute_legal_entity is True

    nr_elig = assess_bidder_eligibility({"bidder_entity_key": "BETA INFRA PVT LTD", "matched_cin": "U54321MH2018PLC200001", **base_feats})
    assert nr_elig.eligibility_status == "eligible_with_restrictions"
    assert nr_elig.is_verified_cin_entity is False
    assert nr_elig.candidate_cin_unverified == "U54321MH2018PLC200001"

    unres_elig = assess_bidder_eligibility({"bidder_entity_key": "GAMMA TRADERS", "matched_cin": None, **base_feats})
    assert unres_elig.eligibility_status == "eligible_with_restrictions"
    assert unres_elig.can_attribute_legal_entity is False

    for token in ("NIL", "NA", "N/A", "TEST", ".", "--", "000123", "AB", "", None):
        is_ph, _ = classify_placeholder_key(token)
        assert is_ph is True
        ph_elig = assess_bidder_eligibility({"bidder_entity_key": token, **base_feats})
        assert ph_elig.eligibility_status == "excluded_placeholder"

    insuff = assess_bidder_eligibility({"bidder_entity_key": "VALID SPARSE BIDDER", "awards_received_count": 1.0})
    assert insuff.eligibility_status == "insufficient_evidence"


def test_ml_signal_service_enforces_model_versions_and_blocks_lof_v100(tmp_path: Path):
    _, reg, df = _setup_stage6_fixture(tmp_path)
    svc = ValidatedMLSignalService(reg)
    row = df.iloc[119].to_dict()

    signals, agreement = svc.score_bidder_models(row, entity_resolution_status="resolved")
    by_name = {s.model_name: s for s in signals}
    assert by_name["isolation_forest"].signal_state == "available"
    assert by_name["isolation_forest"].model_version == "v1.0.0"
    assert by_name["statistical_baseline"].signal_state == "available"
    assert by_name["lof"].signal_state == "experimental"
    assert by_name["lof"].model_version == "v1.1.0"
    assert agreement.primary_flagged is True
    assert agreement.status == "primary_and_supporting_corroborated"

    with pytest.raises(ForbiddenModelVersionError):
        svc.score_bidder_models(row, entity_resolution_status="resolved", requested_versions={"lof": "v1.0.0"})

    # Missing LOF v1.1.0 degrades gracefully without blocking IF / Stat
    _, reg_no_lof, df2 = _setup_stage6_fixture(tmp_path / "nolof", register_lof_v110=False)
    signals_nolof, ag_nolof = ValidatedMLSignalService(reg_no_lof).score_bidder_models(df2.iloc[119].to_dict(), entity_resolution_status="resolved")
    assert next(s for s in signals_nolof if s.model_name == "lof").signal_state == "unavailable"
    assert ag_nolof.primary_flagged is True

    # Non-finite score handling never treats NaN/inf as normal
    class _BrokenReg(ModelRegistry):
        pass

    sigs = [
        ModelSignal(model_name="isolation_forest", model_version="v1.0.0", role="primary", model_status="invalid", signal_state="invalid"),
        ModelSignal(model_name="statistical_baseline", model_version="v1.0.0", role="supporting", model_status="unavailable", signal_state="unavailable"),
    ]
    ag = summarize_model_agreement(sigs)
    assert ag.status == "primary_unavailable"
    assert "not treated as normal" in ag.consensus_note


def test_behavioral_and_relationship_analyzers_respect_source_restrictions(tmp_path: Path):
    # Low-volume single-org bidder must NOT trigger elevated concentration flag despite top_share=1.0
    low_vol = analyze_bidder_behavior(
        {
            "awards_received_count": 2,
            "observed_tenders_count": 2,
            "unique_organisations_count": 1,
            "max_org_award_count": 2,
            "top_org_award_share": 1.0,
            "max_consecutive_org_wins": 2,
            "graph_degree": 2,
            "total_awarded_value": 1.0,
            "avg_contract_value": 0.5,
        }
    )
    by_code = {b.indicator_code: b for b in low_vol}
    assert by_code["ORGANISATION_CONCENTRATION"].is_flagged is False
    assert by_code["FINANCIAL_ZERO_OR_SMALL_CONVENTION"].is_flagged is False

    # High concentration + extreme numeric financial values keep financial non-dominant
    high_conc = analyze_bidder_behavior(
        {
            "awards_received_count": 70,
            "observed_tenders_count": 65,
            "unique_organisations_count": 2,
            "max_org_award_count": 60,
            "top_org_award_share": 0.857,
            "max_consecutive_org_wins": 12,
            "graph_degree": 55,
            "total_awarded_value": 9e9,
            "avg_contract_value": 1.3e8,
        }
    )
    hc_map = {b.indicator_code: b for b in high_conc}
    assert hc_map["AWARD_ACTIVITY_VOLUME"].severity == "elevated"
    assert hc_map["ORGANISATION_CONCENTRATION"].is_flagged is True
    assert hc_map["CONSECUTIVE_ORG_WIN_STREAK"].is_flagged is True
    assert hc_map["FINANCIAL_HIGH_NUMERIC_SCALE_UNVERIFIED_UNITS"].is_flagged is False

    # Relationship analyzer: no shared_director/ownership claims; placeholder targets marked
    paths, _, df = _setup_stage6_fixture(tmp_path)
    repo = AnalyticalBidderRepository(paths)
    obs, total_edges, meta = analyze_bidder_relationships("U99999KA2020PTC999999", df.iloc[119].to_dict(), repo)
    assert total_edges == 2
    assert any(o.relationship_type == "shared_registered_address" for o in obs)
    assert any(o.related_entity_resolution_status == "placeholder_unverified" for o in obs if o.related_entity_key == "NIL")
    combined_text = " ".join(o.interpretation + " " + o.limitations for o in obs).lower()
    assert "director names are absent" in combined_text or "absent" in combined_text
    assert "non-anomalous" in meta["giant_component_note"].lower()

    # Empty relationships and missing graph features behave cleanly
    no_rel_obs, no_rel_total, no_rel_meta = analyze_bidder_relationships("UNKNOWN_REL_BIDDER", {"bidder_entity_key": "UNKNOWN_REL_BIDDER"}, repo)
    assert no_rel_total == 0
    assert no_rel_obs == []
    assert no_rel_meta["graph_degree"] is None


def test_evidence_and_priority_rules_prevent_false_escalation():
    row = {f: 1.0 for f in PRIMARY_MODEL_FEATURES}
    row.update({"bidder_entity_key": "NIL", "matched_cin": None, "awards_received_count": 100.0, "total_awarded_value": 1e9})
    elig_ph = assess_bidder_eligibility(row)
    pri_ph = assess_investigation_priority(
        eligibility=elig_ph,
        ml_signals=[ModelSignal(model_name="isolation_forest", model_version="v1.0.0", role="primary", model_status="ok", signal_state="available", anomaly_score=0.75, threshold=0.55, is_anomaly=True)],
        agreement=summarize_model_agreement([]),
        behavioral_indicators=[],
        relationship_observations=[],
        feature_row=row,
    )
    assert pri_ph.investigation_priority == "insufficient_data"
    assert pri_ph.priority_heuristic_score == 0.0

    # Experimental LOF-only anomaly stays 'low'
    row_norm = {f: 1.0 for f in PRIMARY_MODEL_FEATURES}
    row_norm.update({"bidder_entity_key": "GAMMA TRADERS", "total_awarded_value": 500000.0})
    elig_unres = assess_bidder_eligibility(row_norm)
    lof_only_sigs = [
        ModelSignal(model_name="isolation_forest", model_version="v1.0.0", role="primary", model_status="ok", signal_state="available", anomaly_score=0.35, threshold=0.55, is_anomaly=False),
        ModelSignal(model_name="statistical_baseline", model_version="v1.0.0", role="supporting", model_status="ok", signal_state="available", anomaly_score=1.2, threshold=6.5, is_anomaly=False),
        ModelSignal(model_name="lof", model_version="v1.1.0", role="experimental_secondary", model_status="experimental", signal_state="experimental", anomaly_score=3.2, threshold=1.49, is_anomaly=True),
    ]
    ag_lof = summarize_model_agreement(lof_only_sigs)
    pri_lof = assess_investigation_priority(
        eligibility=elig_unres,
        ml_signals=lof_only_sigs,
        agreement=ag_lof,
        behavioral_indicators=analyze_bidder_behavior(row_norm),
        relationship_observations=[],
        feature_row=row_norm,
    )
    assert pri_lof.investigation_priority == "low"
    assert "fraud_probability" not in pri_lof.model_dump()

    # Financial zero-value IF flag without behavioral/relationship corroboration is capped <= 24
    row_zero = {f: 1.0 for f in PRIMARY_MODEL_FEATURES}
    row_zero.update({"bidder_entity_key": "ZERO PORTAL VENDOR", "total_awarded_value": 0.0})
    if_only_zero = [
        ModelSignal(model_name="isolation_forest", model_version="v1.0.0", role="primary", model_status="ok", signal_state="available", anomaly_score=0.60, threshold=0.55, is_anomaly=True),
    ]
    pri_zero = assess_investigation_priority(
        eligibility=assess_bidder_eligibility(row_zero),
        ml_signals=if_only_zero,
        agreement=summarize_model_agreement(if_only_zero),
        behavioral_indicators=analyze_bidder_behavior(row_zero),
        relationship_observations=[],
        feature_row=row_zero,
    )
    assert pri_zero.priority_heuristic_score <= 24.0
    assert pri_zero.investigation_priority in {"low", "moderate"}


def test_stage6_api_endpoints_and_backward_compatibility(tmp_path: Path):
    paths, reg, _ = _setup_stage6_fixture(tmp_path)
    app.dependency_overrides[get_analytical_data_paths] = lambda: paths
    app.dependency_overrides[get_model_registry] = lambda: reg
    try:
        with TestClient(app) as client:
            # 1. Stage 4 backwards compatibility
            s4 = client.get("/api/v1/bidders/U12345KA2015PTC100000")
            assert s4.status_code == 200
            assert s4.json()["data"]["resolution_status"] == "resolved"

            # 2. Full intelligence on corroborated outlier
            intel = client.get("/api/v1/bidders/U99999KA2020PTC999999/intelligence")
            assert intel.status_code == 200
            body = intel.json()["data"]
            assert body["eligibility"]["is_verified_cin_entity"] is True
            assert body["priority_assessment"]["investigation_priority"] in {"elevated", "high"}
            assert "fraud_probability" not in body["priority_assessment"]
            assert "non-causal" in json.dumps(body["explanation"]).lower()
            # Ensure no raw filesystem paths leak into HTTP response
            assert str(tmp_path) not in intel.text

            # 3. Needs-review bidder preserves unverified restriction
            nr = client.get("/api/v1/bidders/BETA REVIEW BUILDERS PRIVATE LIMITED/intelligence")
            assert nr.status_code == 200
            assert nr.json()["data"]["eligibility"]["is_verified_cin_entity"] is False
            assert nr.json()["data"]["eligibility"]["candidate_cin_unverified"] == "U54321MH2018PLC200001"

            # 4. Placeholder bidder never gets high priority
            ph = client.get("/api/v1/bidders/NIL/intelligence")
            assert ph.status_code == 200
            assert ph.json()["data"]["eligibility"]["eligibility_status"] == "excluded_placeholder"
            assert ph.json()["data"]["priority_assessment"]["investigation_priority"] == "insufficient_data"

            # 5. Sub-endpoints: evidence (paginated + filtered), behavior, relationships, priority, overview
            ev = client.get("/api/v1/bidders/U99999KA2020PTC999999/intelligence/evidence?page=1&page_size=3&category=statistical_anomaly")
            assert ev.status_code == 200
            assert ev.json()["data"]["page_size"] == 3
            assert all(i["evidence_category"] == "statistical_anomaly" for i in ev.json()["data"]["items"])

            beh = client.get("/api/v1/bidders/DELTA ZERO PORTAL FIRM/intelligence/behavior")
            assert beh.status_code == 200
            assert beh.json()["data"]["financial_units_verified"] is False

            rel = client.get("/api/v1/bidders/U99999KA2020PTC999999/intelligence/relationships?page=1&page_size=5")
            assert rel.status_code == 200
            assert rel.json()["data"]["total_relationship_edges"] == 2

            pri = client.get("/api/v1/bidders/U99999KA2020PTC999999/intelligence/priority")
            assert pri.status_code == 200
            assert "heuristic" in pri.json()["data"]["disclaimer"].lower()

            ov = client.get("/api/v1/intelligence/overview")
            assert ov.status_code == 200
            assert ov.json()["data"]["dataset_rows"] == 120
            assert "lof:v1.0.0" in ov.json()["data"]["restricted_legacy_models"]

            # 6. Error handling: 404, 400, 422, 503
            assert client.get("/api/v1/bidders/DOES_NOT_EXIST_XYZ/intelligence").status_code == 404
            assert client.get("/api/v1/bidders/   /intelligence").status_code == 400
            assert client.get("/api/v1/bidders/U99999KA2020PTC999999/intelligence/evidence?category=bogus").status_code == 422

            # Corrupt dataset -> 503
            (paths.features_root / "bidder_features.parquet").write_bytes(b"corrupt")
            assert client.get("/api/v1/bidders/U99999KA2020PTC999999/intelligence").status_code == 503

            # Missing dataset -> 503
            (paths.features_root / "bidder_features.parquet").unlink()
            assert client.get("/api/v1/bidders/U99999KA2020PTC999999/intelligence").status_code == 503
            assert client.get("/api/v1/intelligence/overview").status_code == 503
    finally:
        app.dependency_overrides.clear()
        clear_model_cache()
