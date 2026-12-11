# Owner: Vishal | Module: Bidder ML Readiness
"""Unit tests for Stage 3.6 data quality auditing, leakage checks, and ML readiness reports."""

from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.ml_readiness import (
    QualityReportConfig,
    assess_feature_quality,
    evaluate_ml_readiness,
    generate_stage_3_quality_report,
)


def test_assess_feature_quality_flags_leakage_and_constant_columns() -> None:
    df = pd.DataFrame(
        {
            "awards_received_count": [1, 2, 3, 100],
            "constant_col": [1, 1, 1, 1],
            "all_null_col": [None, None, None, None],
        }
    )
    audit = assess_feature_quality(df, "bidder_features")

    assert "post_award_only" in audit["bidder_features.awards_received_count"]["data_leakage_risk"]
    assert audit["bidder_features.awards_received_count"]["outliers_iqr"] == 1
    assert audit["bidder_features.constant_col"]["suitability"] == "unsuitable_constant_or_all_null"
    assert audit["bidder_features.all_null_col"]["suitability"] == "unsuitable_constant_or_all_null"


def test_evaluate_ml_readiness_forbids_fake_supervised_labels() -> None:
    df = pd.DataFrame(
        {
            "awards_received_count": list(range(1, 26)),
            "total_awarded_value": [float(i * 1000) for i in range(1, 26)],
            "top_org_award_share": [0.5] * 25,
            "graph_degree_centrality": [0.1] * 25,
        }
    )
    ml = evaluate_ml_readiness(df, {"graph_nodes": 30, "graph_edges": 40}, {"entity_resolution_summary": {"resolved": 20}})
    assert ml["anomaly_detection"]["isolation_forest_ready"] is True
    assert ml["graph_analysis"]["ready"] is True
    assert ml["supervised_learning"]["ready"] is False
    assert ml["supervised_learning"]["trustworthy_labels_available"] is False


def test_generate_stage_3_quality_report_writes_json_and_md(tmp_path: Path) -> None:
    raw_root = tmp_path / "raw"
    extracted_root = tmp_path / "extracted"
    clean_root = tmp_path / "clean"
    integrated_root = tmp_path / "integrated"
    features_root = tmp_path / "features" / "v1"
    for p in (raw_root, extracted_root, clean_root, integrated_root, features_root):
        p.mkdir(parents=True)

    pq.write_table(
        pa.Table.from_pandas(
            pd.DataFrame(
                {
                    "bidder_entity_key": ["B1", "B2"],
                    "awards_received_count": [2, 1],
                    "total_awarded_value": [10000.0, 5000.0],
                }
            ),
            preserve_index=False,
        ),
        features_root / "bidder_features.parquet",
    )

    cfg = QualityReportConfig(
        raw_root=raw_root,
        extracted_root=extracted_root,
        clean_root=clean_root,
        integrated_root=integrated_root,
        features_root=features_root,
        report_json_path=tmp_path / "stage_3_quality_report.json",
        report_md_path=tmp_path / "stage_3_quality_report.md",
        acquisition_report_path=raw_root / "acquisition_report.json",
    )
    report = generate_stage_3_quality_report(cfg)

    assert cfg.report_json_path.exists()
    assert cfg.report_md_path.exists()
    assert cfg.acquisition_report_path.exists()
    assert report["ml_readiness"]["supervised_learning"]["ready"] is False
