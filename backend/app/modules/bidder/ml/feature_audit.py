# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Phase 5.1 & 5.2: Automated feature, leakage, correlation, and entity-resolution audit."""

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

from app.modules.bidder.pipeline.config import DATA_DIR, FEATURES_DATA_DIR

logger = logging.getLogger(__name__)

IDENTIFIER_COLUMNS: tuple[str, ...] = (
    "bidder_entity_key",
    "matched_cin",
    "bidder_display_name",
)

TEMPORAL_METADATA_COLUMNS: tuple[str, ...] = (
    "first_award_date_iso",
    "last_award_date_iso",
)

FEATURE_DESCRIPTIONS: dict[str, str] = {
    "bidder_entity_key": "Canonical entity grouping key (resolved CIN or normalized bidder name key).",
    "matched_cin": "MCA Corporate Identification Number (verified for resolved rows; candidate only on needs_review).",
    "bidder_display_name": "Representative cleaned bidder display name.",
    "awards_received_count": "Total Award-of-Contract records attributed to this bidder entity.",
    "observed_tenders_count": "Distinct tender IDs associated with won awards for this entity.",
    "historical_award_rate": "Intended win rate; always NULL because losing-bidder denominators are absent.",
    "unique_organisations_count": "Distinct awarding organisations for this bidder entity.",
    "unique_categories_count": "Distinct tender types/categories won by this bidder entity.",
    "total_awarded_value": "Sum of non-null numeric contract values across won awards.",
    "avg_contract_value": "Mean numeric contract value across non-null won awards.",
    "median_contract_value": "Median numeric contract value across non-null won awards.",
    "recent_awards_count": "Count of won awards within the most recent 365-day window.",
    "source_record_count": "Row count contributing to entity aggregation (exact duplicate of awards_received_count).",
    "first_award_date_iso": "Earliest contract/AOC ISO timestamp for this bidder entity.",
    "last_award_date_iso": "Latest contract/AOC ISO timestamp for this bidder entity.",
    "max_org_award_count": "Maximum number of awards won from any single organisation.",
    "top_org_award_share": "Share of awards won from the single most frequent awarding organisation.",
    "max_consecutive_org_wins": "Longest chronological win streak at the same awarding organisation.",
    "low_bid_count_awards": "Count of won awards where AOC-reported bids received <= 2 (winning records only).",
    "low_bid_count_share": "Share of won awards with non-null AOC bid count <= 2 (proxy only; lacks losing bids).",
    "single_bidder_awards": "Count of won awards where AOC-reported bids received == 1 (winning records only).",
    "org_rotation_partner_count": "Count of alternating co-winner partners within shared awarding organisations.",
    "graph_degree": "Degree of bidder node in Stage 3 procurement graph.",
    "graph_weighted_degree": "Sum of edge weights incident on bidder node.",
    "graph_degree_centrality": "Normalized graph degree centrality (exact scalar multiple of graph_degree).",
    "connected_component_size": "Size of connected component containing the bidder node.",
    "graph_community_id": "Louvain/greedy community index label (nominal identifier, NOT ordinal).",
}

# Primary validated feature set used by Stage 5 unsupervised anomaly models
PRIMARY_MODEL_FEATURES: tuple[str, ...] = (
    "awards_received_count",
    "observed_tenders_count",
    "unique_organisations_count",
    "unique_categories_count",
    "total_awarded_value",
    "avg_contract_value",
    "median_contract_value",
    "max_org_award_count",
    "top_org_award_share",
    "max_consecutive_org_wins",
    "org_rotation_partner_count",
    "graph_degree",
    "graph_weighted_degree",
    "connected_component_size",
)

HEAVY_TAILED_LOG_FEATURES: tuple[str, ...] = (
    "awards_received_count",
    "observed_tenders_count",
    "unique_organisations_count",
    "total_awarded_value",
    "avg_contract_value",
    "median_contract_value",
    "max_org_award_count",
    "max_consecutive_org_wins",
    "org_rotation_partner_count",
    "graph_degree",
    "graph_weighted_degree",
    "connected_component_size",
)

FEATURE_GROUPS: dict[str, tuple[str, ...]] = {
    "financial_scale": ("total_awarded_value", "avg_contract_value", "median_contract_value"),
    "award_concentration": ("max_org_award_count", "top_org_award_share", "max_consecutive_org_wins"),
    "participation_volume": ("awards_received_count", "observed_tenders_count", "unique_organisations_count", "unique_categories_count"),
    "graph_structure": ("org_rotation_partner_count", "graph_degree", "graph_weighted_degree", "connected_component_size"),
}

EXCLUSION_REASONS: dict[str, str] = {
    "bidder_entity_key": "Entity identifier — excluded to prevent identifier memorization/leakage.",
    "matched_cin": "MCA registration identifier — excluded to prevent identity leakage; candidate-only on needs_review rows.",
    "bidder_display_name": "Free-text entity name identifier — excluded from numeric model matrix.",
    "first_award_date_iso": "Temporal metadata string — retained for temporal validation splits, excluded from feature vector.",
    "last_award_date_iso": "Temporal metadata string — retained for temporal validation splits, excluded from feature vector.",
    "historical_award_rate": "100% null because losing-bidder denominators do not exist in tenders_aoc.",
    "recent_awards_count": "99.99% zeros (mean=0.000116) distorted by outlier portal date 9999-01-01 shifting the 365-day cutoff.",
    "source_record_count": "Exact 1:1 duplicate of awards_received_count (r = 1.0000); excluded to avoid double-weighting volume.",
    "graph_degree_centrality": "Exact scalar multiple of graph_degree (r = 1.0000); graph_degree retained instead.",
    "graph_community_id": "Nominal cluster ID integer assigned by community detection; arithmetic magnitude has no meaning.",
    "low_bid_count_awards": "Derived from portal-reported AOC bid count on winning awards only; lacks individual losing-bid prices.",
    "low_bid_count_share": "Derived solely from AOC-reported Number of bids received <= 2 on winning records; does NOT measure true competitive bid spreads or underbidding.",
    "single_bidder_awards": "Derived solely from AOC-reported Number of bids received == 1 on winning records; portal gaps prevent validating true single-bidder participation.",
}


def classify_entity_resolution(df: pd.DataFrame) -> pd.Series:
    """Distinguish verified `resolved`, uncertain `needs_review`, and `unresolved` rows."""
    key = df["bidder_entity_key"].astype("string")
    cin = df["matched_cin"].astype("string") if "matched_cin" in df.columns else pd.Series([pd.NA] * len(df), index=df.index, dtype="string")
    has_cin = cin.notna() & (cin.str.strip() != "")
    is_resolved = has_cin & (key.str.upper() == cin.str.upper())
    out = pd.Series("unresolved", index=df.index, dtype="object")
    out.loc[has_cin & (~is_resolved)] = "needs_review"
    out.loc[is_resolved] = "resolved"
    return out


def run_feature_audit(
    feature_path: Path,
    output_md_path: Path,
    output_json_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Compute complete statistical, semantic, missingness, correlation, and leakage audit."""
    table = pq.read_table(feature_path)
    df = table.to_pandas()
    total_rows = int(len(df))

    res_series = classify_entity_resolution(df)
    res_counts = {str(k): int(v) for k, v in res_series.value_counts().items()}

    columns_audit: list[dict[str, Any]] = []
    numeric_cols: list[str] = []
    constant_cols: list[str] = []
    high_missing_cols: list[str] = []

    for col in df.columns:
        s = df[col]
        missing_cnt = int(s.isna().sum())
        missing_pct = round((missing_cnt / total_rows) * 100.0, 4) if total_rows else 0.0
        non_null = s.dropna()
        nunique = int(non_null.nunique()) if not non_null.empty else 0

        if missing_pct >= 50.0:
            high_missing_cols.append(col)
        if nunique <= 1:
            constant_cols.append(col)

        is_num = pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)
        stats: dict[str, Any] = {
            "min": None,
            "max": None,
            "mean": None,
            "median": None,
            "std": None,
            "p95": None,
            "p99": None,
            "skewness": None,
            "iqr_outliers": 0,
        }
        dist_note = "categorical/identifier"
        if is_num and not non_null.empty:
            numeric_cols.append(col)
            vals = pd.to_numeric(non_null, errors="coerce").dropna()
            if not vals.empty:
                q1 = float(vals.quantile(0.25))
                q3 = float(vals.quantile(0.75))
                iqr = q3 - q1
                iqr_outliers = int(((vals < q1 - 1.5 * iqr) | (vals > q3 + 1.5 * iqr)).sum()) if iqr > 0 else 0
                skew_val = float(vals.skew()) if len(vals) > 2 else 0.0
                if np.isnan(skew_val):
                    skew_val = 0.0
                stats = {
                    "min": round(float(vals.min()), 6),
                    "max": round(float(vals.max()), 6),
                    "mean": round(float(vals.mean()), 6),
                    "median": round(float(vals.median()), 6),
                    "std": round(float(vals.std(ddof=0)), 6),
                    "p95": round(float(vals.quantile(0.95)), 6),
                    "p99": round(float(vals.quantile(0.99)), 6),
                    "skewness": round(skew_val, 3),
                    "iqr_outliers": iqr_outliers,
                }
                if abs(skew_val) >= 2.0:
                    dist_note = "heavily right-skewed" if skew_val > 0 else "heavily left-skewed"
                elif nunique <= 1:
                    dist_note = "constant"
                else:
                    dist_note = "moderate/bounded"
        elif nunique == 0:
            dist_note = "all_null"

        included = col in PRIMARY_MODEL_FEATURES
        role = (
            "identifier"
            if col in IDENTIFIER_COLUMNS
            else (
                "temporal_metadata"
                if col in TEMPORAL_METADATA_COLUMNS
                else ("all_null" if nunique == 0 else ("numeric" if is_num else "other"))
            )
        )
        decision = "INCLUDE" if included else "EXCLUDE"
        reason = (
            "Validated numeric behavioural/structural feature."
            if included
            else EXCLUSION_REASONS.get(col, "Excluded after semantic audit.")
        )

        columns_audit.append(
            {
                "feature_name": col,
                "dtype": str(s.dtype),
                "role": role,
                "description": FEATURE_DESCRIPTIONS.get(col, ""),
                "missing_count": missing_cnt,
                "missing_pct": missing_pct,
                "nunique": nunique,
                "distribution": dist_note,
                **stats,
                "decision": decision,
                "decision_reason": reason,
            }
        )

    # Pairwise correlations among valid non-constant numeric columns
    corr_cols = [c for c in numeric_cols if c not in constant_cols]
    high_corr_pairs: list[dict[str, Any]] = []
    if corr_cols and total_rows > 1:
        corr_df = df[corr_cols].corr(method="pearson")
        for i, c1 in enumerate(corr_cols):
            for c2 in corr_cols[i + 1 :]:
                val = corr_df.loc[c1, c2]
                if pd.notna(val) and abs(float(val)) >= 0.85:
                    high_corr_pairs.append(
                        {"feature_a": c1, "feature_b": c2, "pearson_r": round(float(val), 4)}
                    )

    # Temporal span inspection
    temporal_info: dict[str, Any] = {}
    for tc in TEMPORAL_METADATA_COLUMNS:
        if tc in df.columns:
            parsed = pd.to_datetime(df[tc], errors="coerce", utc=True).dropna()
            if not parsed.empty:
                temporal_info[tc] = {
                    "non_null_rows": int(len(parsed)),
                    "min_date": parsed.min().isoformat(),
                    "max_date": parsed.max().isoformat(),
                    "p80_cutoff_date": parsed.quantile(0.80).isoformat(),
                }

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "feature_file": feature_path.name,
        "total_rows": total_rows,
        "total_columns": len(df.columns),
        "included_features": list(PRIMARY_MODEL_FEATURES),
        "excluded_features": [c for c in df.columns if c not in PRIMARY_MODEL_FEATURES],
        "entity_resolution_coverage": res_counts,
        "constant_columns": constant_cols,
        "high_missingness_columns": high_missing_cols,
        "high_correlation_pairs": high_corr_pairs,
        "temporal_coverage": temporal_info,
        "columns": columns_audit,
    }

    output_md_path.parent.mkdir(parents=True, exist_ok=True)
    output_md_path.write_text(_render_audit_markdown(report), encoding="utf-8")
    if output_json_path is not None:
        output_json_path.parent.mkdir(parents=True, exist_ok=True)
        output_json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _render_audit_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# TenderGuard Stage 5 — Feature Audit & Semantics Report",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Dataset: `{report['feature_file']}` | Rows: **{report['total_rows']:,}** | Columns: **{report['total_columns']}**",
        "",
        "## 1. Entity Resolution Coverage Policy",
        f"- Coverage breakdown: `{report['entity_resolution_coverage']}`",
        "- **Policy**: All `bidder_entity_key` records are scored to avoid silently dropping ~95% of public procurement entities, while `matched_cin`, `bidder_entity_key`, and `bidder_display_name` are **strictly excluded** from model features.",
        "- `needs_review` candidate CINs are **never** treated as verified identity information; `entity_resolution_status` (`resolved` / `needs_review` / `unresolved`) is preserved verbatim alongside every model output.",
        "",
        "## 2. Special Audit: `low_bid_count_share` & Competition Proxies",
        "- **Source**: `aoc_details.number_of_bids_received` across **winning AOC contracts only**.",
        "- **Limitation**: `fireboy21/tenders_aoc` does not contain losing bidder identities or losing bid amounts. Thus `low_bid_count_share`, `low_bid_count_awards`, and `single_bidder_awards` cannot verify competitive bid spreads or underbidding and are **EXCLUDED** from the primary Stage 5 model matrix (evaluated separately in feature ablation only).",
        "- **Recommended future definition**: When full tender bid opening sheets become available, compute actual bidder-count per tender, 2nd-lowest-to-winning bid spread %, and losing-to-estimated ratios.",
        "",
        "## 3. Feature Statistics & Inclusion Decisions",
        "| Feature | Dtype | Role | Missing % | Unique | Min | Median | Mean | Max | Std | Skew | Decision | Reason |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |",
    ]
    for c in report["columns"]:
        lines.append(
            f"| `{c['feature_name']}` | `{c['dtype']}` | {c['role']} | {c['missing_pct']:.2f}% | "
            f"{c['nunique']:,} | {c['min']} | {c['median']} | {c['mean']} | {c['max']} | "
            f"{c['std']} | {c['skewness']} | **{c['decision']}** | {c['decision_reason']} |"
        )

    lines.extend(["", "## 4. High Correlation Pairs (|r| >= 0.85)"])
    for pair in report["high_correlation_pairs"]:
        lines.append(f"- `{pair['feature_a']}` <-> `{pair['feature_b']}`: `r = {pair['pearson_r']}`")
    if not report["high_correlation_pairs"]:
        lines.append("- None detected.")

    lines.extend(["", "## 5. Temporal Coverage"])
    for tc, info in report["temporal_coverage"].items():
        lines.append(
            f"- `{tc}`: non_null={info['non_null_rows']:,}, min=`{info['min_date']}`, "
            f"p80=`{info['p80_cutoff_date']}`, max=`{info['max_date']}`"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    parser = argparse.ArgumentParser(description="Run Stage 5 Phase 5.1/5.2 feature audit.")
    parser.add_argument(
        "--feature-path",
        type=Path,
        default=FEATURES_DATA_DIR / "tenders_aoc" / "v1" / "bidder_features.parquet",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=DATA_DIR / "ml" / "stage5" / "feature_audit_report.md",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=DATA_DIR / "ml" / "stage5" / "feature_audit_report.json",
    )
    args = parser.parse_args()
    rep = run_feature_audit(args.feature_path, args.output_md, args.output_json)
    print(
        json.dumps(
            {
                "total_rows": rep["total_rows"],
                "included_features": len(rep["included_features"]),
                "excluded_features": len(rep["excluded_features"]),
                "entity_resolution_coverage": rep["entity_resolution_coverage"],
                "high_correlation_pairs": len(rep["high_correlation_pairs"]),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
