# Owner: Vishal | Module: Bidder Feature Engineering
"""Stage 3.5.6: Versioned feature dataset orchestrator and feature dictionary generator."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.award_features import (
    compute_award_behaviour_features,
    compute_tender_level_features,
)
from app.modules.bidder.pipeline.company_relationship_features import (
    compute_company_relationship_edges,
)
from app.modules.bidder.pipeline.config import FEATURES_DATA_DIR, PROCESSED_DATA_DIR
from app.modules.bidder.pipeline.graph_features import (
    build_procurement_graph,
    compute_graph_features,
)
from app.modules.bidder.pipeline.participation_features import (
    compute_bidder_participation_features,
)

logger = logging.getLogger(__name__)

FEATURE_DICTIONARY: list[dict[str, str]] = [
    {
        "feature_name": "awards_received_count",
        "description": "Count of Award-of-Contract records won by the bidder entity.",
        "dtype": "int64",
        "source_fields": "aoc_details.selected_bidder, company_resolution",
        "calculation": "Count of award rows grouped by bidder_entity_key",
        "missing_handling": "0 only when bidder exists in graph without awards; never fabricated",
        "time_window": "Full observed period",
        "limitations": "Reflects winning outcomes only; losing bids are not present in tenders_aoc",
    },
    {
        "feature_name": "historical_award_rate",
        "description": "Share of participated tenders won.",
        "dtype": "float64/null",
        "source_fields": "Not available in tenders_aoc",
        "calculation": "Intentionally None when total bids denominator is missing",
        "missing_handling": "Preserved as None (never coerced to 0)",
        "time_window": "N/A",
        "limitations": "Denominator unavailable in AOC-only dataset",
    },
    {
        "feature_name": "total_awarded_value",
        "description": "Sum of parsed numeric Contract Value across won awards.",
        "dtype": "float64",
        "source_fields": "aoc_details.contract_value_amount",
        "calculation": "Sum of non-null numeric contract values",
        "missing_handling": "None if all awards lack numeric Contract Value",
        "time_window": "Full observed period",
        "limitations": "Currency unit heterogeneity (e.g. INR vs lakhs) retained as reported",
    },
    {
        "feature_name": "top_org_award_share",
        "description": "Fraction of a bidder's awards coming from its single most frequent awarding organisation.",
        "dtype": "float64",
        "source_fields": "aoc_details.organisation_name",
        "calculation": "max(awards_per_org) / total_awards",
        "missing_handling": "None when organisation_name is missing across all rows",
        "time_window": "Full observed period",
        "limitations": "High concentration is an analytical indicator, not proof of collusion",
    },
    {
        "feature_name": "low_bid_count_share",
        "description": "Fraction of awards where Number of bids received <= 2.",
        "dtype": "float64",
        "source_fields": "aoc_details.number_of_bids_received",
        "calculation": "count(bids <= 2) / count(non-null bids)",
        "missing_handling": "None when number_of_bids_received is absent",
        "time_window": "Full observed period",
        "limitations": "Portal scraping gaps may leave bid count null",
    },
    {
        "feature_name": "graph_degree_centrality",
        "description": "Normalized degree centrality of the bidder node in the procurement relationship graph.",
        "dtype": "float64",
        "source_fields": "awards + relationship_edges",
        "calculation": "networkx.degree_centrality on bidder-tender-organisation graph",
        "missing_handling": "0.0 for isolated nodes",
        "time_window": "Full observed graph",
        "limitations": "Graph communities reflect structural co-occurrence, not collusion",
    },
]


@dataclass(frozen=True)
class FeaturePipelineConfig:
    """Configuration for Stage 3.5 versioned feature generation."""

    integrated_root: Path = PROCESSED_DATA_DIR / "tenders_aoc_integrated"
    features_root: Path = FEATURES_DATA_DIR / "tenders_aoc"
    version: str = "v1"


def _read_parquet_dir(
    directory: Path, columns: list[str] | None = None
) -> pd.DataFrame:
    if not directory.exists():
        return pd.DataFrame()
    parts = sorted(directory.glob("part_*.parquet"))
    if not parts:
        return pd.DataFrame()
    if columns is not None:
        avail = set(pq.read_schema(parts[0]).names)
        selected = [c for c in columns if c in avail]
        return pd.concat([pq.read_table(p, columns=selected).to_pandas() for p in parts], ignore_index=True)
    return pd.concat([pq.read_table(p).to_pandas() for p in parts], ignore_index=True)


def _write_parquet(df: pd.DataFrame, path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, tmp, compression="snappy")
    tmp.replace(path)
    return int(len(df))


def run_feature_pipeline(cfg: FeaturePipelineConfig) -> dict[str, Any]:
    """Generate versioned bidder, tender, relationship-edge, and graph feature Parquet tables."""
    awards_df = _read_parquet_dir(
        cfg.integrated_root / "award_records",
        columns=[
            "internal_id",
            "tender_id",
            "organisation_name",
            "org_name_clean",
            "tender_type",
            "contract_date_iso",
            "published_date_iso",
            "aoc_date_iso",
            "contract_value_amount",
            "number_of_bids_received",
            "selected_bidder_name_clean",
            "selected_bidder_match_key",
            "matched_cin",
            "resolution_status",
            "match_confidence",
            "match_evidence",
        ],
    )
    tenders_df = _read_parquet_dir(
        cfg.integrated_root / "integrated_tenders",
        columns=[
            "tender_id",
            "emd_amount",
            "bid_submission_start_iso",
            "bid_submission_end_iso",
        ],
    )
    companies_df = _read_parquet_dir(
        cfg.integrated_root / "company_profiles",
        columns=[
            "cin_normalized",
            "company_name_match_key",
            "registered_office_address_clean",
        ],
    )
    if not awards_df.empty and not companies_df.empty and "matched_cin" in awards_df.columns:
        relevant_cins = set(awards_df["matched_cin"].dropna().astype(str))
        if relevant_cins:
            companies_df = companies_df[
                companies_df["cin_normalized"].astype(str).isin(relevant_cins)
            ].copy()

    logger.info("Loaded Stage 3.4 inputs: awards=%d tenders=%d companies=%d", len(awards_df), len(tenders_df), len(companies_df))
    participation_df = compute_bidder_participation_features(awards_df)
    logger.info("Computed bidder participation features: rows=%d", len(participation_df))
    award_beh_df = compute_award_behaviour_features(awards_df)
    logger.info("Computed award behaviour features: rows=%d", len(award_beh_df))
    tender_feat_df = compute_tender_level_features(awards_df, tenders_df)
    logger.info("Computed tender-level features: rows=%d", len(tender_feat_df))
    rel_edges_df = compute_company_relationship_edges(companies_df, awards_df)
    logger.info("Computed relationship edges: rows=%d", len(rel_edges_df))
    graph = build_procurement_graph(awards_df, rel_edges_df)
    logger.info("Built procurement graph: nodes=%d edges=%d", graph.number_of_nodes(), graph.number_of_edges())
    graph_feat_df = compute_graph_features(graph)
    logger.info("Computed graph features: rows=%d", len(graph_feat_df))

    bidder_features_df = participation_df.copy()
    if not bidder_features_df.empty and not award_beh_df.empty:
        bidder_features_df = bidder_features_df.merge(
            award_beh_df, on="bidder_entity_key", how="left"
        )
    if not bidder_features_df.empty and not graph_feat_df.empty:
        bidder_features_df = bidder_features_df.merge(
            graph_feat_df, on="bidder_entity_key", how="left"
        )

    out_dir = cfg.features_root / cfg.version
    out_dir.mkdir(parents=True, exist_ok=True)

    written_counts = {
        "bidder_features": _write_parquet(bidder_features_df, out_dir / "bidder_features.parquet"),
        "tender_features": _write_parquet(tender_feat_df, out_dir / "tender_features.parquet"),
        "relationship_edges": _write_parquet(rel_edges_df, out_dir / "relationship_edges.parquet"),
        "graph_features": _write_parquet(graph_feat_df, out_dir / "graph_features.parquet"),
    }

    dict_path = out_dir / "feature_dictionary.json"
    dict_path.write_text(json.dumps(FEATURE_DICTIONARY, indent=2), encoding="utf-8")

    summary = {
        "version": cfg.version,
        "output_dir": str(out_dir),
        "feature_counts": written_counts,
        "graph_nodes": graph.number_of_nodes(),
        "graph_edges": graph.number_of_edges(),
        "feature_dictionary_path": str(dict_path),
    }
    (out_dir / "_feature_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate Stage 3.5 versioned bidder features.")
    parser.add_argument("--version", default="v1")
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = parse_args()
    summary = run_feature_pipeline(FeaturePipelineConfig(version=args.version))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
