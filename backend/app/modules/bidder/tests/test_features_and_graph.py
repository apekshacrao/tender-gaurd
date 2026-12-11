# Owner: Vishal | Module: Bidder Feature Engineering
"""Unit tests for Stage 3.5 bidder, award, relationship, and NetworkX graph features (synthetic fixtures)."""

from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.award_features import (
    compute_award_behaviour_features,
    compute_tender_level_features,
)
from app.modules.bidder.pipeline.bidder_features import FeaturePipelineConfig, run_feature_pipeline
from app.modules.bidder.pipeline.company_relationship_features import (
    compute_company_relationship_edges,
)
from app.modules.bidder.pipeline.graph_features import (
    build_procurement_graph,
    compute_graph_features,
)
from app.modules.bidder.pipeline.participation_features import (
    compute_bidder_participation_features,
)


def _synthetic_awards_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "internal_id": "SYN-A1",
                "tender_id": "SYN-T1",
                "organisation_name": "Org Alpha",
                "tender_type": "Works",
                "contract_date_iso": "2026-01-10T00:00:00+00:00",
                "published_date_iso": "2026-01-01T00:00:00+00:00",
                "contract_value_amount": 100000.0,
                "number_of_bids_received": 1,
                "selected_bidder_name_clean": "Firm One",
                "selected_bidder_match_key": "FIRM ONE",
                "matched_cin": "U11111KA2020PTC000001",
                "resolution_status": "resolved",
                "match_confidence": 0.95,
                "match_evidence": "{}",
            },
            {
                "internal_id": "SYN-A2",
                "tender_id": "SYN-T2",
                "organisation_name": "Org Alpha",
                "tender_type": "Works",
                "contract_date_iso": "2026-02-10T00:00:00+00:00",
                "published_date_iso": "2026-02-01T00:00:00+00:00",
                "contract_value_amount": 200000.0,
                "number_of_bids_received": 2,
                "selected_bidder_name_clean": "Firm One",
                "selected_bidder_match_key": "FIRM ONE",
                "matched_cin": "U11111KA2020PTC000001",
                "resolution_status": "resolved",
                "match_confidence": 0.95,
                "match_evidence": "{}",
            },
            {
                "internal_id": "SYN-A3",
                "tender_id": "SYN-T3",
                "organisation_name": "Org Alpha",
                "tender_type": "Services",
                "contract_date_iso": "2026-03-10T00:00:00+00:00",
                "published_date_iso": "2026-03-01T00:00:00+00:00",
                "contract_value_amount": None,
                "number_of_bids_received": 4,
                "selected_bidder_name_clean": "Firm Two",
                "selected_bidder_match_key": "FIRM TWO",
                "matched_cin": None,
                "resolution_status": "unresolved",
                "match_confidence": 0.0,
                "match_evidence": "{}",
            },
        ]
    )


def test_participation_award_and_tender_features_respect_missing_denominators() -> None:
    awards_df = _synthetic_awards_df()
    part_df = compute_bidder_participation_features(awards_df, reference_date="2026-04-01T00:00:00+00:00")
    firm1 = part_df[part_df["bidder_entity_key"] == "U11111KA2020PTC000001"].iloc[0]
    firm2 = part_df[part_df["bidder_entity_key"] == "FIRM TWO"].iloc[0]

    assert firm1["awards_received_count"] == 2
    assert pd.isna(firm1["historical_award_rate"])  # missing losing-bidder denominator
    assert firm1["total_awarded_value"] == 300000.0
    assert firm1["avg_contract_value"] == 150000.0
    assert pd.isna(firm2["total_awarded_value"])  # missing value is NOT treated as 0

    beh_df = compute_award_behaviour_features(awards_df)
    beh1 = beh_df[beh_df["bidder_entity_key"] == "U11111KA2020PTC000001"].iloc[0]
    assert beh1["max_consecutive_org_wins"] == 2
    assert beh1["low_bid_count_awards"] == 2
    assert beh1["single_bidder_awards"] == 1
    assert beh1["org_rotation_partner_count"] == 1

    tenders_df = pd.DataFrame(
        [
            {
                "tender_id": "SYN-T1",
                "emd_amount": 5000.0,
                "bid_submission_start_iso": "2026-01-01T00:00:00+00:00",
                "bid_submission_end_iso": "2026-01-08T00:00:00+00:00",
            }
        ]
    )
    tfeat = compute_tender_level_features(awards_df, tenders_df)
    row1 = tfeat[tfeat["tender_id"] == "SYN-T1"].iloc[0]
    assert row1["tender_duration_days"] == 7.0
    assert row1["award_delay_days"] == 9.0
    assert row1["award_to_emd_ratio"] == 20.0
    assert bool(row1["is_low_competition"]) is True


def test_relationship_edges_and_networkx_graph_features() -> None:
    companies_df = pd.DataFrame(
        [
            {
                "cin_normalized": "U11111KA2020PTC000001",
                "company_name_match_key": "ALPHA TECH SOLUTIONS PRIVATE LIMITED",
                "registered_office_address_clean": "Plot 42, Electronics City, Bengaluru",
            },
            {
                "cin_normalized": "U22222KA2021PTC000002",
                "company_name_match_key": "ALPHA TECH SOLUTION PRIVATE LIMITED",
                "registered_office_address_clean": "Plot 42, Electronics City, Bengaluru",
            },
        ]
    )
    awards_df = _synthetic_awards_df()
    edges_df = compute_company_relationship_edges(companies_df, awards_df)
    rel_types = set(edges_df["relationship_type"].tolist())
    assert "shared_registered_address" in rel_types
    assert "similar_legal_name" in rel_types
    assert "shared_awarding_organisation" in rel_types
    assert "shared_director" not in rel_types

    graph = build_procurement_graph(awards_df, edges_df)
    assert graph.number_of_nodes() >= 6
    assert graph.number_of_edges() >= 5
    gfeat = compute_graph_features(graph)
    assert not gfeat.empty
    assert (gfeat["graph_degree"] >= 1).all()


def test_run_feature_pipeline_writes_versioned_parquet_and_dictionary(tmp_path: Path) -> None:
    int_root = tmp_path / "integrated"
    feat_root = tmp_path / "features"
    for d in ("award_records", "integrated_tenders", "company_profiles"):
        (int_root / d).mkdir(parents=True)

    pq.write_table(
        pa.Table.from_pandas(_synthetic_awards_df(), preserve_index=False),
        int_root / "award_records" / "part_000001.parquet",
    )
    pq.write_table(
        pa.Table.from_pandas(
            pd.DataFrame([{"tender_id": "SYN-T1", "emd_amount": 5000.0}]),
            preserve_index=False,
        ),
        int_root / "integrated_tenders" / "part_000001.parquet",
    )
    pq.write_table(
        pa.Table.from_pandas(
            pd.DataFrame(
                [
                    {
                        "cin_normalized": "U11111KA2020PTC000001",
                        "company_name_match_key": "FIRM ONE",
                        "registered_office_address_clean": "10 Main Street, Bengaluru",
                    }
                ]
            ),
            preserve_index=False,
        ),
        int_root / "company_profiles" / "part_000001.parquet",
    )

    summary = run_feature_pipeline(
        FeaturePipelineConfig(integrated_root=int_root, features_root=feat_root, version="v_test")
    )
    assert summary["feature_counts"]["bidder_features"] == 2
    assert (feat_root / "v_test" / "bidder_features.parquet").exists()
    assert (feat_root / "v_test" / "feature_dictionary.json").exists()
