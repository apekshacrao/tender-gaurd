# Owner: Vishal | Module: Bidder Data Pipeline
"""Unit tests for Stage 3.4 join-key investigation, integration, and entity resolution (synthetic fixtures)."""

from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.entity_resolution import CompanyResolutionIndex
from app.modules.bidder.pipeline.integration import (
    IntegrationPipelineConfig,
    integrate_tender_tables,
    investigate_join_keys,
    run_integration_pipeline,
)


def test_join_key_investigation_and_conflict_preservation() -> None:
    tenders_df = pd.DataFrame(
        [
            {"internal_id": "IID-1", "tender_id": "TID-1", "reference_number": "R1"},
            {"internal_id": "IID-2", "tender_id": "TID-2", "reference_number": "R2"},
            {"internal_id": "IID-3", "tender_id": "TID-3", "reference_number": "R3"},
        ]
    )
    tender_details_df = pd.DataFrame(
        [
            {"internal_id": "IID-1", "tender_id": "TID-1", "tender_reference_number": "R1"},
            {"internal_id": "IID-2", "tender_id": "TID-CONFLICT", "tender_reference_number": "R2"},
        ]
    )
    aoc_df = pd.DataFrame([{"internal_id": "AOC-1", "tender_id": "TID-1", "ref_no": "R1"}])
    aoc_det_df = pd.DataFrame([{"internal_id": "AOC-1", "tender_id": "TID-1", "tender_ref_no": "R1"}])

    jk = investigate_join_keys(tenders_df, tender_details_df, aoc_df, aoc_det_df)
    assert jk["key_profiles"]["tenders"]["internal_id"]["is_unique_when_non_null"] is True
    assert jk["cross_table_coverage"]["tenders_to_tender_details_on_internal_id"]["matched_distinct_keys"] == 2

    integrated, unmatched, stats = integrate_tender_tables(tenders_df, tender_details_df)
    assert stats["integrated_rows"] == 1
    assert stats["conflicts"] == 1
    assert stats["unmatched_rows"] == 2
    assert list(integrated["internal_id"]) == ["IID-1"]
    assert set(unmatched["internal_id"]) == {"IID-2", "IID-3"}


def test_staged_entity_resolution_confidence_and_no_blind_merges() -> None:
    companies = [
        {
            "cin_normalized": "U12345KA2020PTC000001",
            "company_name_raw": "APEX INFRA PRIVATE LIMITED",
            "company_name_match_key": "APEX INFRA PRIVATE LIMITED",
            "registered_state_clean": "Karnataka",
            "registered_office_address_clean": "10 MG Road, Bengaluru",
        },
        {
            "cin_normalized": "U99999MH2019PTC000002",
            "company_name_raw": "ZENITH BUILDERS LIMITED",
            "company_name_match_key": "ZENITH BUILDERS LIMITED",
            "registered_state_clean": "Maharashtra",
            "registered_office_address_clean": "22 Marine Drive, Mumbai",
        },
    ]
    index = CompanyResolutionIndex(companies)

    # 1. Exact CIN match
    m1 = index.resolve_bidder("M/s Apex (U12345KA2020PTC000001)")
    assert m1.match_method == "exact_cin"
    assert m1.match_confidence == 1.0
    assert m1.resolution_status == "resolved"

    # 2. Exact normalized name match + address evidence
    m2 = index.resolve_bidder("M/s Apex Infra Pvt. Ltd.", bidder_address="10 MG Road, Bengaluru", bidder_state="Karnataka")
    assert m2.match_method == "exact_normalized_name"
    assert m2.resolution_status == "resolved"
    assert m2.match_confidence >= 0.94

    # 3. Controlled fuzzy match stays in needs_review (never auto-merged!)
    m3 = index.resolve_bidder("Zenith Builder Limited")
    assert m3.match_method == "fuzzy_name"
    assert m3.resolution_status == "needs_review"

    # 4. Unmatched entity
    m4 = index.resolve_bidder("Totally Unknown Enterprises")
    assert m4.match_method == "none"
    assert m4.resolution_status == "unresolved"


def test_run_integration_pipeline_creates_integrated_and_unmatched_outputs(tmp_path: Path) -> None:
    clean_root = tmp_path / "clean"
    integrated_root = tmp_path / "integrated"
    for sub in ("tenders", "tender_details", "aoc_tenders", "aoc_details", "registered_companies"):
        (clean_root / sub).mkdir(parents=True)

    pq.write_table(
        pa.Table.from_pandas(
            pd.DataFrame([{"internal_id": "IID-1", "tender_id": "TID-1", "title_clean": "Bridge"}]),
            preserve_index=False,
        ),
        clean_root / "tenders" / "part_000001.parquet",
    )
    pq.write_table(
        pa.Table.from_pandas(
            pd.DataFrame([{"internal_id": "IID-1", "tender_id": "TID-1", "emd_amount": 5000.0}]),
            preserve_index=False,
        ),
        clean_root / "tender_details" / "part_000001.parquet",
    )
    pq.write_table(
        pa.Table.from_pandas(
            pd.DataFrame(
                [
                    {"internal_id": "AOC-1", "tender_id": "TID-1", "org_name_clean": "PWD", "aoc_date_iso": "2026-01-10T00:00:00"},
                    {"internal_id": "AOC-2", "tender_id": "TID-9", "org_name_clean": "PWD", "aoc_date_iso": "2026-01-11T00:00:00"},
                ]
            ),
            preserve_index=False,
        ),
        clean_root / "aoc_tenders" / "part_000001.parquet",
    )
    pq.write_table(
        pa.Table.from_pandas(
            pd.DataFrame(
                [
                    {
                        "internal_id": "AOC-1",
                        "tender_id": "TID-1",
                        "organisation_name": "PWD",
                        "contract_date_iso": "2026-01-12T00:00:00",
                        "contract_value_amount": 100000.0,
                        "number_of_bids_received": 2,
                        "selected_bidder_name_raw": "Apex Infra Pvt Ltd",
                        "selected_bidder_name_clean": "Apex Infra Pvt Ltd",
                        "selected_bidder_match_key": "APEX INFRA PRIVATE LIMITED",
                        "selected_bidder_address": "10 MG Road, Bengaluru",
                    },
                    {
                        "internal_id": "AOC-2",
                        "tender_id": "TID-9",
                        "organisation_name": "PWD",
                        "contract_date_iso": "2026-01-13T00:00:00",
                        "contract_value_amount": 50000.0,
                        "number_of_bids_received": 1,
                        "selected_bidder_name_raw": "Unregistered Solo Firm",
                        "selected_bidder_name_clean": "Unregistered Solo Firm",
                        "selected_bidder_match_key": "UNREGISTERED SOLO FIRM",
                        "selected_bidder_address": None,
                    },
                ]
            ),
            preserve_index=False,
        ),
        clean_root / "aoc_details" / "part_000001.parquet",
    )
    pq.write_table(
        pa.Table.from_pandas(
            pd.DataFrame(
                [
                    {
                        "cin_normalized": "U12345KA2020PTC000001",
                        "company_name_raw": "APEX INFRA PRIVATE LIMITED",
                        "company_name_clean": "APEX INFRA PRIVATE LIMITED",
                        "company_name_match_key": "APEX INFRA PRIVATE LIMITED",
                        "company_status": "ACTV",
                        "date_of_registration_iso": "2020-01-01T00:00:00",
                        "registered_state_clean": "Karnataka",
                        "authorized_cap_num": 100000.0,
                        "paidup_capital_num": 50000.0,
                        "registered_office_address_clean": "10 MG Road, Bengaluru",
                        "email_clean": "apex@example.invalid",
                    }
                ]
            ),
            preserve_index=False,
        ),
        clean_root / "registered_companies" / "part_000001.parquet",
    )

    report = run_integration_pipeline(
        IntegrationPipelineConfig(clean_root=clean_root, integrated_root=integrated_root)
    )
    assert report["outputs_row_counts"]["integrated_tenders"] == 1
    assert report["outputs_row_counts"]["award_records"] == 2
    assert report["outputs_row_counts"]["unmatched_bidders"] == 1
    assert report["cross_stage_tender_id_matches"] == 1
    assert report["entity_resolution_summary"] == {"resolved": 1, "unresolved": 1}
