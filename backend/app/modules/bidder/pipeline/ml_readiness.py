# Owner: Vishal | Module: Bidder ML Readiness
"""Stage 3.6 & 4.5: Acquisition reporting, data/feature quality auditing, and ML readiness."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.config import (
    FEATURES_DATA_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    SOURCE_ASSETS,
)

logger = logging.getLogger(__name__)

POST_AWARD_LEAKAGE_FEATURES: frozenset[str] = frozenset(
    {
        "awards_received_count",
        "observed_tenders_count",
        "total_awarded_value",
        "avg_contract_value",
        "median_contract_value",
        "recent_awards_count",
        "max_org_award_count",
        "top_org_award_share",
        "max_consecutive_org_wins",
        "low_bid_count_awards",
        "low_bid_count_share",
        "single_bidder_awards",
        "org_rotation_partner_count",
        "award_amount",
        "award_delay_days",
        "award_to_emd_ratio",
        "graph_degree",
        "graph_weighted_degree",
        "graph_degree_centrality",
        "connected_component_size",
        "graph_community_id",
    }
)


@dataclass(frozen=True)
class QualityReportConfig:
    """Paths for Stage 4.5 acquisition report and Stage 3.6 ML readiness outputs."""

    raw_root: Path = RAW_DATA_DIR / "tenders_aoc"
    extracted_root: Path = PROCESSED_DATA_DIR / "tenders_aoc"
    clean_root: Path = PROCESSED_DATA_DIR / "tenders_aoc_clean"
    integrated_root: Path = PROCESSED_DATA_DIR / "tenders_aoc_integrated"
    features_root: Path = FEATURES_DATA_DIR / "tenders_aoc" / "v1"
    report_json_path: Path = PROCESSED_DATA_DIR / "stage_3_quality_report.json"
    report_md_path: Path = PROCESSED_DATA_DIR / "stage_3_quality_report.md"
    acquisition_report_path: Path = RAW_DATA_DIR / "tenders_aoc" / "acquisition_report.json"


def _read_json_if_exists(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _read_parquet_dir(directory: Path, max_parts: Optional[int] = None) -> pd.DataFrame:
    if not directory.exists():
        return pd.DataFrame()
    parts = sorted(directory.glob("part_*.parquet"))
    if max_parts is not None:
        parts = parts[:max_parts]
    if not parts:
        return pd.DataFrame()
    return pd.concat([pq.read_table(p).to_pandas() for p in parts], ignore_index=True)


def _parquet_dir_stats(directory: Path) -> dict[str, Any]:
    if not directory.exists():
        return {"parquet_files": 0, "total_rows": 0, "total_bytes": 0}
    parts = sorted(directory.glob("part_*.parquet"))
    if not parts:
        single = [p for p in sorted(directory.glob("*.parquet"))]
        parts = single
    total_rows = sum(int(pq.read_metadata(p).num_rows) for p in parts)
    total_bytes = sum(int(p.stat().st_size) for p in parts)
    return {
        "parquet_files": len(parts),
        "total_rows": total_rows,
        "total_bytes": total_bytes,
    }


def build_acquisition_report(cfg: QualityReportConfig) -> dict[str, Any]:
    """Assemble Stage 4.5 acquisition report across registered_companies, aoc_tenders, and tenders_vps."""
    assets_report: dict[str, Any] = {}

    # 1. registered_companies.csv
    comp_spec = SOURCE_ASSETS["companies"]
    comp_dir = cfg.extracted_root / "registered_companies"
    comp_ckpt = _read_json_if_exists(comp_dir / "_checkpoint.json")
    comp_pq = _parquet_dir_stats(comp_dir)
    comp_completed = bool(comp_ckpt.get("completed", False))
    assets_report["registered_companies"] = {
        "source_filename": comp_spec.filename,
        "source_size_bytes": comp_spec.expected_size_bytes,
        "expected_sha256": comp_spec.expected_sha256,
        "download_status": "streamed_directly" if comp_completed else ("partial" if comp_pq["parquet_files"] else "not_started"),
        "source_tables": ["registered_companies"],
        "source_row_counts": {"registered_companies": comp_ckpt.get("rows_read_from_source")},
        "extracted_row_counts": {"registered_companies": comp_pq["total_rows"]},
        "failed_records": comp_ckpt.get("malformed_rows_count", 0),
        "duplicate_rows_skipped": comp_ckpt.get("duplicate_rows_skipped", 0),
        "parquet_files": comp_pq["parquet_files"],
        "total_output_bytes": comp_pq["total_bytes"],
        "validation_status": "valid" if comp_completed and comp_pq["total_rows"] > 0 else "incomplete",
    }

    # 2 & 3. SQLite databases (aoc & tenders)
    for key, stem in (("aoc", "aoc_tenders"), ("tenders", "tenders_vps")):
        spec = SOURCE_ASSETS[key]
        raw_db = cfg.raw_root / spec.filename
        part_db = cfg.raw_root / f"{spec.filename}.part"
        dl_state = _read_json_if_exists(cfg.raw_root / f"{spec.filename}.download.json")
        ext_summary = _read_json_if_exists(cfg.extracted_root / stem / "_extraction_summary.json")

        if raw_db.exists() and raw_db.stat().st_size == spec.expected_size_bytes:
            dl_status = "completed"
        elif part_db.exists():
            dl_status = f"in_progress ({part_db.stat().st_size}/{spec.expected_size_bytes} bytes)"
        else:
            dl_status = dl_state.get("status", "not_started")

        tables_map = ext_summary.get("tables", {})
        src_counts: dict[str, Any] = {}
        ext_counts: dict[str, Any] = {}
        failed_total = 0
        pq_files_total = 0
        pq_bytes_total = 0

        for tbl_name in spec.tables:
            tbl_stats = _parquet_dir_stats(cfg.extracted_root / stem / tbl_name)
            tbl_meta = tables_map.get(tbl_name, {})
            src_counts[tbl_name] = tbl_meta.get("source_row_count")
            ext_counts[tbl_name] = tbl_stats["total_rows"]
            failed_total += int(tbl_meta.get("errors_count", 0))
            pq_files_total += tbl_stats["parquet_files"]
            pq_bytes_total += tbl_stats["total_bytes"]

        all_valid = bool(ext_summary.get("all_row_counts_valid", False)) and dl_status == "completed"
        assets_report[key] = {
            "source_filename": spec.filename,
            "source_size_bytes": spec.expected_size_bytes,
            "expected_sha256": spec.expected_sha256,
            "download_status": dl_status,
            "source_tables": list(spec.tables),
            "source_row_counts": src_counts,
            "extracted_row_counts": ext_counts,
            "failed_records": failed_total,
            "parquet_files": pq_files_total,
            "total_output_bytes": pq_bytes_total,
            "validation_status": "valid" if all_valid else "incomplete",
        }

    overall_complete = all(a["validation_status"] == "valid" for a in assets_report.values())
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall_status": "complete" if overall_complete else "partial",
        "assets": assets_report,
    }
    cfg.acquisition_report_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.acquisition_report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def assess_parquet_dir_quality(directory: Path, name: str) -> dict[str, Any]:
    """Measure missingness, temporal, and geographic coverage streaming part-by-part in bounded RAM."""
    parts = sorted(directory.glob("part_*.parquet")) if directory.exists() else []
    if not parts:
        return {"dataset": name, "rows": 0, "status": "empty"}

    total = 0
    missing_counts: dict[str, int] = {}
    date_stats: dict[str, dict[str, Any]] = {}
    geo_counts: dict[str, int] = {}
    geo_col: Optional[str] = None
    columns: list[str] = []

    for part in parts:
        df = pq.read_table(part).to_pandas()
        if df.empty:
            continue
        if not columns:
            columns = [str(c) for c in df.columns]
            missing_counts = {c: 0 for c in columns}
            geo_col = next((c for c in ("registered_state_clean", "org_name_clean") if c in df.columns), None)

        total += int(len(df))
        for col in columns:
            if col in df.columns:
                missing_counts[col] += int(df[col].isna().sum())

        for dc in [c for c in columns if c.endswith("_iso")]:
            parsed = pd.to_datetime(df[dc], errors="coerce", utc=True).dropna()
            if not parsed.empty:
                st = date_stats.setdefault(dc, {"valid_count": 0, "min": None, "max": None})
                st["valid_count"] += int(len(parsed))
                pmin, pmax = parsed.min().isoformat(), parsed.max().isoformat()
                if st["min"] is None or pmin < st["min"]:
                    st["min"] = pmin
                if st["max"] is None or pmax > st["max"]:
                    st["max"] = pmax

        if geo_col and geo_col in df.columns:
            for k, v in df[geo_col].dropna().value_counts().head(25).items():
                geo_counts[str(k)] = geo_counts.get(str(k), 0) + int(v)

    if total == 0:
        return {"dataset": name, "rows": 0, "status": "empty"}

    missing_pct = {c: round((cnt / total) * 100.0, 2) for c, cnt in missing_counts.items()}
    temporal = {
        dc: {
            "valid_count": st["valid_count"],
            "valid_pct": round((st["valid_count"] / total) * 100.0, 2),
            "min": st["min"],
            "max": st["max"],
        }
        for dc, st in date_stats.items()
    }
    top_geo = dict(sorted(geo_counts.items(), key=lambda item: item[1], reverse=True)[:10])
    return {
        "dataset": name,
        "rows": total,
        "missing_pct_by_column": missing_pct,
        "temporal_coverage": temporal,
        "top_geographic_or_org": top_geo,
    }


def assess_feature_quality(df: pd.DataFrame, table_name: str) -> dict[str, dict[str, Any]]:
    """Audit every engineered feature for missingness, constant values, cardinality, outliers, and leakage."""
    if df.empty:
        return {}

    total = int(len(df))
    results: dict[str, dict[str, Any]] = {}
    for col in df.columns:
        series = df[col]
        missing_cnt = int(series.isna().sum())
        missing_pct = round((missing_cnt / total) * 100.0, 2)
        non_null = series.dropna()
        cardinality = int(non_null.nunique()) if not non_null.empty else 0
        is_constant = cardinality <= 1

        outliers_iqr = 0
        numeric_summary: dict[str, float] = {}
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series) and not non_null.empty:
            vals = pd.to_numeric(non_null, errors="coerce").dropna()
            if not vals.empty:
                q1 = float(vals.quantile(0.25))
                q3 = float(vals.quantile(0.75))
                iqr = q3 - q1
                if iqr > 0:
                    lower = q1 - 1.5 * iqr
                    upper = q3 + 1.5 * iqr
                    outliers_iqr = int(((vals < lower) | (vals > upper)).sum())
                numeric_summary = {
                    "min": round(float(vals.min()), 4),
                    "median": round(float(vals.median()), 4),
                    "mean": round(float(vals.mean()), 4),
                    "max": round(float(vals.max()), 4),
                }

        leakage_risk = (
            "post_award_only (must NOT be used for pre-award prediction)"
            if col in POST_AWARD_LEAKAGE_FEATURES
            else "low_if_time_windowed"
        )
        if missing_pct == 100.0 or is_constant:
            suitability = "unsuitable_constant_or_all_null"
        elif col in POST_AWARD_LEAKAGE_FEATURES:
            suitability = "suitable_post_award_anomaly_and_graph_only"
        else:
            suitability = "suitable"

        results[f"{table_name}.{col}"] = {
            "missing_count": missing_cnt,
            "missing_pct": missing_pct,
            "is_constant": is_constant,
            "cardinality": cardinality,
            "outliers_iqr": outliers_iqr,
            "numeric_summary": numeric_summary,
            "data_leakage_risk": leakage_risk,
            "suitability": suitability,
        }
    return results


def evaluate_ml_readiness(
    bidder_feat_df: pd.DataFrame,
    graph_summary: dict[str, Any],
    integration_report: dict[str, Any],
) -> dict[str, Any]:
    """Assess readiness for Anomaly Detection, Graph Analysis, and Supervised Learning."""
    n_bidders = int(len(bidder_feat_df))
    numeric_cols = [
        c
        for c in bidder_feat_df.select_dtypes(include=[np.number]).columns
        if c in {"awards_received_count", "total_awarded_value", "avg_contract_value", "top_org_award_share", "low_bid_count_share", "graph_degree_centrality"}
        and bidder_feat_df[c].notna().any()
    ]
    anomaly_ready = n_bidders >= 20 and len(numeric_cols) >= 3

    return {
        "anomaly_detection": {
            "isolation_forest_ready": anomaly_ready,
            "local_outlier_factor_ready": anomaly_ready,
            "statistical_anomaly_ready": n_bidders > 0 and len(numeric_cols) >= 1,
            "observed_bidder_rows": n_bidders,
            "usable_numeric_features": numeric_cols,
            "notes": (
                "Unsupervised anomaly detection is appropriate for flagging extreme contract concentration, "
                "low-competition streaks, and outlier award values, subject to entity-resolution coverage."
            ),
        },
        "graph_analysis": {
            "ready": graph_summary.get("graph_nodes", 0) > 0 and graph_summary.get("graph_edges", 0) > 0,
            "graph_nodes": graph_summary.get("graph_nodes", 0),
            "graph_edges": graph_summary.get("graph_edges", 0),
            "entity_resolution_summary": integration_report.get("entity_resolution_summary", {}),
            "notes": (
                "NetworkX graph captures bidder-tender-organisation and verified shared-address edges. "
                "Communities reflect structural co-occurrence, NOT proof of collusion."
            ),
        },
        "supervised_learning": {
            "ready": False,
            "trustworthy_labels_available": False,
            "ground_truth_provenance": None,
            "notes": (
                "NOT READY for supervised collusion classification: fireboy21/tenders_aoc contains raw "
                "procurement notices and awards without verified fraud/collusion labels. Do NOT treat "
                "unflagged records as verified non-collusive negatives. Use unsupervised anomaly detection, "
                "graph analysis, and deterministic rules until investigator-verified labels are collected."
            ),
        },
    }


def generate_stage_3_quality_report(cfg: QualityReportConfig) -> dict[str, Any]:
    """Generate machine-readable JSON and Markdown Stage 3 quality & ML readiness reports."""
    acquisition = build_acquisition_report(cfg)
    cleaning_summary = _read_json_if_exists(cfg.clean_root / "_cleaning_summary.json")
    for ds_name in ("registered_companies", "tenders", "tender_details", "aoc_tenders", "aoc_details"):
        if ds_name not in cleaning_summary:
            ckpt = _read_json_if_exists(cfg.clean_root / ds_name / "_checkpoint.json")
            if ckpt:
                cleaning_summary[ds_name] = {
                    "dataset": ds_name,
                    "status": "completed",
                    "parts_processed": len(ckpt.get("completed_parts", [])),
                    "total_rows": ckpt.get("total_rows", 0),
                    "clean_rows": ckpt.get("clean_rows", 0),
                    "quarantined_rows": ckpt.get("quarantined_rows", 0),
                    "flag_counts": ckpt.get("flag_counts", {}),
                }
    integration_report = _read_json_if_exists(cfg.integrated_root / "_integration_report.json")
    feature_summary = _read_json_if_exists(cfg.features_root / "_feature_summary.json")

    dataset_quality = {
        "registered_companies": assess_parquet_dir_quality(
            cfg.clean_root / "registered_companies", "registered_companies"
        ),
        "integrated_awards": assess_parquet_dir_quality(
            cfg.integrated_root / "award_records", "award_records"
        ),
        "integrated_tenders": assess_parquet_dir_quality(
            cfg.integrated_root / "integrated_tenders", "integrated_tenders"
        ),
    }

    bidder_feat_path = cfg.features_root / "bidder_features.parquet"
    tender_feat_path = cfg.features_root / "tender_features.parquet"
    bidder_feat_df = pq.read_table(bidder_feat_path).to_pandas() if bidder_feat_path.exists() else pd.DataFrame()
    tender_feat_df = pq.read_table(tender_feat_path).to_pandas() if tender_feat_path.exists() else pd.DataFrame()

    feature_quality: dict[str, Any] = {}
    feature_quality.update(assess_feature_quality(bidder_feat_df, "bidder_features"))
    feature_quality.update(assess_feature_quality(tender_feat_df, "tender_features"))

    ml_readiness = evaluate_ml_readiness(bidder_feat_df, feature_summary, integration_report)

    known_limitations = [
        "fireboy21/tenders_aoc AOC records contain only selected/winning bidders, not losing bidder identities or bid amounts; true bid-spread collusion and win-rate denominators are unavailable.",
        "registered_companies.csv does not contain director identities, so shared_director relationships cannot be inferred from it.",
        "Monetary strings in scraped portals can reflect heterogeneous reporting units (e.g. INR vs lakhs) and empty/unparseable values.",
        "No verified collusion labels exist; supervised learning cannot be trained without investigator-confirmed ground truth.",
    ]

    if acquisition.get("overall_status") == "complete" and feature_summary.get("feature_counts"):
        recommended_next_steps = [
            "Proceed to Stage 4: train unsupervised anomaly scoring (Isolation Forest / LOF) on versioned bidder_features.parquet.",
            "Expose evidence-backed bidder intelligence alerts and graph exploration endpoints via the FastAPI bidder module.",
            "Collect investigator feedback (confirmed/dismissed alerts) over time before evaluating supervised modeling.",
        ]
    else:
        recommended_next_steps = [
            "Complete downloading and batched Parquet extraction of any pending SQLite assets (aoc_tenders.db / tenders_vps.db).",
            "Re-run cleaning, integration, feature engineering, and quality assessment over the full extracted datasets.",
            "Proceed to Stage 4: unsupervised anomaly scoring (Isolation Forest / LOF) and graph-based investigative triage inside TenderGuard's bidder service.",
        ]

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "acquisition": acquisition,
        "cleaning": cleaning_summary,
        "integration": integration_report,
        "feature_engineering": feature_summary,
        "dataset_quality": dataset_quality,
        "feature_quality": feature_quality,
        "ml_readiness": ml_readiness,
        "known_limitations": known_limitations,
        "recommended_next_steps": recommended_next_steps,
    }

    cfg.report_json_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.report_json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    cfg.report_md_path.write_text(_render_markdown_report(report), encoding="utf-8")
    return report


def _render_markdown_report(report: dict[str, Any]) -> str:
    acq = report["acquisition"]
    ml = report["ml_readiness"]
    lines = [
        "# TenderGuard Stage 3 — Data Quality & ML Readiness Report",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Overall Acquisition Status: **`{acq['overall_status']}`**",
        "",
        "## 1. Acquisition Summary",
        "| Asset | File | Download Status | Extracted Rows | Parquet Files | Validation |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for key, info in acq.get("assets", {}).items():
        lines.append(
            f"| `{key}` | `{info['source_filename']}` | `{info['download_status']}` | "
            f"`{info['extracted_row_counts']}` | {info['parquet_files']} | `{info['validation_status']}` |"
        )

    lines.extend(["", "## 2. Cleaning & Integration Summary"])
    cleaning = report.get("cleaning") or {}
    for ds_name, ds_info in cleaning.items():
        lines.append(
            f"- **{ds_name}**: status=`{ds_info.get('status')}`, total={ds_info.get('total_rows', 0)}, "
            f"clean={ds_info.get('clean_rows', 0)}, quarantined={ds_info.get('quarantined_rows', 0)}"
        )
    if not cleaning:
        lines.append("- Cleaning pipeline not yet executed on datasets.")

    integ = report.get("integration") or {}
    if integ:
        lines.append(f"- Entity resolution summary: `{integ.get('entity_resolution_summary', {})}`")
        lines.append(f"- Output row counts: `{integ.get('outputs_row_counts', {})}`")

    lines.extend(["", "## 3. Feature Engineering Summary"])
    feat = report.get("feature_engineering") or {}
    lines.append(f"- Version: `{feat.get('version', 'N/A')}`, Counts: `{feat.get('feature_counts', {})}`")
    lines.append(f"- Graph: nodes={feat.get('graph_nodes', 0)}, edges={feat.get('graph_edges', 0)}")

    lines.extend(
        [
            "",
            "## 4. ML Readiness Assessment",
            f"- **Anomaly Detection (Isolation Forest / LOF)**: ready=`{ml['anomaly_detection']['isolation_forest_ready']}` "
            f"(bidders={ml['anomaly_detection']['observed_bidder_rows']}, features={ml['anomaly_detection']['usable_numeric_features']})",
            f"- **Graph Analysis (NetworkX)**: ready=`{ml['graph_analysis']['ready']}` "
            f"(nodes={ml['graph_analysis']['graph_nodes']}, edges={ml['graph_analysis']['graph_edges']})",
            f"- **Supervised Learning**: ready=`{ml['supervised_learning']['ready']}` — {ml['supervised_learning']['notes']}",
            "",
            "## 5. Known Limitations",
        ]
    )
    for item in report.get("known_limitations", []):
        lines.append(f"- {item}")

    lines.extend(["", "## 6. Recommended Next Steps"])
    for item in report.get("recommended_next_steps", []):
        lines.append(f"- {item}")

    return "\n".join(lines) + "\n"


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    cfg = QualityReportConfig()
    report = generate_stage_3_quality_report(cfg)
    print(
        json.dumps(
            {
                "overall_acquisition_status": report["acquisition"]["overall_status"],
                "ml_readiness": report["ml_readiness"],
                "report_json_path": str(cfg.report_json_path),
                "report_md_path": str(cfg.report_md_path),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
