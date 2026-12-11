# Owner: Vishal | Module: Bidder Data Pipeline
"""Stage 3.4: Bounded-RAM join-key investigation, canonical tender/AOC integration, and entity linking."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.config import PROCESSED_DATA_DIR
from app.modules.bidder.pipeline.entity_resolution import (
    DiskBackedCompanyResolutionIndex,
    resolve_bidders_dataframe,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IntegrationPipelineConfig:
    """Configuration for Stage 3.4 tender, AOC, and company integration."""

    clean_root: Path = PROCESSED_DATA_DIR / "tenders_aoc_clean"
    integrated_root: Path = PROCESSED_DATA_DIR / "tenders_aoc_integrated"
    max_company_index_rows: Optional[int] = None
    resume_from_staging: bool = False


def _write_parquet(df: pd.DataFrame, path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, tmp, compression="snappy")
    tmp.replace(path)
    return int(len(df))


def _save_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def profile_join_key(df: pd.DataFrame, col: str) -> dict[str, Any]:
    """Compute uniqueness, null rate, and duplicate rate for a candidate join key."""
    total = int(len(df))
    if col not in df.columns or total == 0:
        return {
            "present": col in df.columns,
            "total_rows": total,
            "non_null_rows": 0,
            "null_pct": 100.0 if total else 0.0,
            "distinct_values": 0,
            "duplicate_values": 0,
            "is_unique_when_non_null": False,
        }

    series = df[col].dropna()
    series = series[series.astype(str).str.strip() != ""]
    non_null = int(len(series))
    distinct = int(series.nunique())
    return {
        "present": True,
        "total_rows": total,
        "non_null_rows": non_null,
        "null_pct": round(((total - non_null) / total) * 100.0, 2),
        "distinct_values": distinct,
        "duplicate_values": non_null - distinct,
        "is_unique_when_non_null": non_null > 0 and non_null == distinct,
    }


def investigate_join_keys(
    tenders_df: pd.DataFrame,
    tender_details_df: pd.DataFrame,
    aoc_tenders_df: pd.DataFrame,
    aoc_details_df: pd.DataFrame,
) -> dict[str, Any]:
    """Inspect candidate identifiers and cross-table match coverage without assuming interchangeability."""
    tables = {
        "tenders": (tenders_df, ["internal_id", "tender_id", "reference_number"]),
        "tender_details": (tender_details_df, ["internal_id", "tender_id", "tender_reference_number"]),
        "aoc_tenders": (aoc_tenders_df, ["internal_id", "tender_id", "ref_no"]),
        "aoc_details": (aoc_details_df, ["internal_id", "tender_id", "tender_ref_no"]),
    }

    key_profiles: dict[str, dict[str, Any]] = {}
    for name, (df, cols) in tables.items():
        key_profiles[name] = {c: profile_join_key(df, c) for c in cols}

    def _overlap(left: pd.DataFrame, right: pd.DataFrame, key: str) -> dict[str, Any]:
        if left.empty or right.empty or key not in left.columns or key not in right.columns:
            return {"matched_left_rows": 0, "left_coverage_pct": 0.0, "matched_distinct_keys": 0}
        lvals = set(left[key].dropna().astype(str))
        rvals = set(right[key].dropna().astype(str))
        shared = lvals & rvals
        matched_rows = int(left[key].astype(str).isin(shared).sum()) if shared else 0
        return {
            "matched_left_rows": matched_rows,
            "left_coverage_pct": round((matched_rows / len(left)) * 100.0, 2) if len(left) else 0.0,
            "matched_distinct_keys": len(shared),
        }

    return {
        "key_profiles": key_profiles,
        "cross_table_coverage": {
            "tenders_to_tender_details_on_internal_id": _overlap(tenders_df, tender_details_df, "internal_id"),
            "aoc_tenders_to_aoc_details_on_internal_id": _overlap(aoc_tenders_df, aoc_details_df, "internal_id"),
            "tenders_to_aoc_tenders_on_tender_id": _overlap(tenders_df, aoc_tenders_df, "tender_id"),
            "tenders_to_aoc_tenders_on_internal_id": _overlap(tenders_df, aoc_tenders_df, "internal_id"),
        },
    }


def _deduplicate_by_canonical_id(df: pd.DataFrame, key: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separate unique canonical rows from conflicting duplicate `internal_id` rows."""
    if df.empty or key not in df.columns:
        return df.copy(), pd.DataFrame(columns=df.columns)
    valid_key = df[key].notna() & (df[key].astype(str).str.strip() != "")
    duplicated_mask = valid_key & df.duplicated(subset=[key], keep="first")
    return df[~duplicated_mask].copy(), df[duplicated_mask].copy()


def integrate_tender_tables(
    tenders_df: pd.DataFrame, tender_details_df: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Integrate `tenders` and `tender_details` strictly on canonical `internal_id`."""
    if tenders_df.empty:
        return pd.DataFrame(), pd.DataFrame(), {"integrated_rows": 0, "unmatched_rows": 0, "conflicts": 0}

    t_unique, t_dups = _deduplicate_by_canonical_id(tenders_df, "internal_id")
    td_unique, td_dups = _deduplicate_by_canonical_id(tender_details_df, "internal_id")

    if td_unique.empty:
        out = t_unique.copy()
        out["has_tender_details"] = False
        out["tender_id_conflict"] = False
        return pd.DataFrame(), out, {
            "integrated_rows": 0,
            "unmatched_rows": int(len(out)),
            "conflicts": 0,
            "duplicate_listing_rows": int(len(t_dups)),
            "duplicate_detail_rows": int(len(td_dups)),
        }

    merged = t_unique.merge(
        td_unique,
        on="internal_id",
        how="outer",
        suffixes=("_listing", "_detail"),
        indicator=True,
    )
    merged["has_tender_details"] = merged["_merge"] == "both"
    merged["tender_id_conflict"] = (
        merged["tender_id_listing"].notna()
        & merged["tender_id_detail"].notna()
        & (merged["tender_id_listing"].astype(str) != merged["tender_id_detail"].astype(str))
    )
    merged["tender_id"] = merged["tender_id_listing"].fillna(merged["tender_id_detail"])

    conflict_mask = merged["tender_id_conflict"]
    matched_mask = (merged["_merge"] == "both") & (~conflict_mask)
    unmatched_mask = ~matched_mask

    integrated = merged[matched_mask].drop(columns=["_merge"]).copy()
    unmatched = merged[unmatched_mask].drop(columns=["_merge"]).copy()

    return integrated, unmatched, {
        "integrated_rows": int(len(integrated)),
        "unmatched_rows": int(len(unmatched)),
        "conflicts": int(conflict_mask.sum()),
        "duplicate_listing_rows": int(len(t_dups)),
        "duplicate_detail_rows": int(len(td_dups)),
    }


def integrate_aoc_tables(
    aoc_tenders_df: pd.DataFrame, aoc_details_df: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Integrate `aoc_tenders` and `aoc_details` strictly on canonical `internal_id`."""
    if aoc_tenders_df.empty and aoc_details_df.empty:
        return pd.DataFrame(), pd.DataFrame(), {"integrated_rows": 0, "unmatched_rows": 0, "conflicts": 0}

    a_unique, a_dups = _deduplicate_by_canonical_id(aoc_tenders_df, "internal_id")
    ad_unique, ad_dups = _deduplicate_by_canonical_id(aoc_details_df, "internal_id")

    if a_unique.empty:
        out = ad_unique.copy()
        out["has_aoc_listing"] = False
        return out, pd.DataFrame(), {"integrated_rows": int(len(out)), "unmatched_rows": 0, "conflicts": 0}

    if ad_unique.empty:
        out = a_unique.copy()
        out["has_aoc_details"] = False
        return pd.DataFrame(), out, {"integrated_rows": 0, "unmatched_rows": int(len(out)), "conflicts": 0}

    merged = a_unique.merge(
        ad_unique,
        on="internal_id",
        how="outer",
        suffixes=("_aoc_listing", "_aoc_detail"),
        indicator=True,
    )
    merged["has_aoc_details"] = merged["_merge"] == "both"
    merged["tender_id_conflict"] = (
        merged["tender_id_aoc_listing"].notna()
        & merged["tender_id_aoc_detail"].notna()
        & (merged["tender_id_aoc_listing"].astype(str) != merged["tender_id_aoc_detail"].astype(str))
    )
    merged["tender_id"] = merged["tender_id_aoc_listing"].fillna(merged["tender_id_aoc_detail"])

    conflict_mask = merged["tender_id_conflict"]
    matched_mask = (merged["_merge"] == "both") & (~conflict_mask)
    unmatched_mask = ~matched_mask

    integrated = merged[matched_mask].drop(columns=["_merge"]).copy()
    unmatched = merged[unmatched_mask].drop(columns=["_merge"]).copy()

    return integrated, unmatched, {
        "integrated_rows": int(len(integrated)),
        "unmatched_rows": int(len(unmatched)),
        "conflicts": int(conflict_mask.sum()),
        "duplicate_aoc_listing_rows": int(len(a_dups)),
        "duplicate_aoc_detail_rows": int(len(ad_dups)),
    }


def _clear_parquet_dir(directory: Path) -> None:
    if directory.exists():
        for pf in directory.glob("part_*.parquet"):
            pf.unlink(missing_ok=True)


def _index_details_in_sqlite(
    parquet_dir: Path,
    conn: sqlite3.Connection,
    table_name: str,
    drop_cols: tuple[str, ...],
) -> tuple[list[str], int]:
    """Stream cleaned detail Parquet parts into a disk-backed SQLite lookup table by `internal_id`."""
    parts = sorted(parquet_dir.glob("part_*.parquet")) if parquet_dir.exists() else []
    if not parts:
        return [], 0

    first_schema = pq.read_schema(parts[0])
    keep_cols = [c for c in first_schema.names if c not in drop_cols]
    col_defs = ", ".join(f'"{c}" TEXT' for c in keep_cols)
    conn.execute(f"DROP TABLE IF EXISTS {table_name}")
    conn.execute(f"CREATE TABLE {table_name} ({col_defs})")

    placeholders = ", ".join("?" for _ in keep_cols)
    inserted = 0
    for idx, part in enumerate(parts, start=1):
        df = pq.read_table(part, columns=keep_cols).to_pandas()
        if df.empty:
            continue
        rows = [
            tuple(None if pd.isna(v) else v for v in rec)
            for rec in df.itertuples(index=False, name=None)
        ]
        conn.executemany(f"INSERT INTO {table_name} VALUES ({placeholders})", rows)
        inserted += len(rows)
        if idx % 20 == 0 or idx == len(parts):
            logger.info("Indexed %s: %d/%d parts (%d rows)", table_name, idx, len(parts), inserted)
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{table_name}_internal_id ON {table_name} (internal_id)")
    conn.commit()
    return keep_cols, inserted


def _profile_key_from_parts(parquet_dir: Path, cols: list[str]) -> dict[str, Any]:
    parts = sorted(parquet_dir.glob("part_*.parquet")) if parquet_dir.exists() else []
    if not parts:
        return {c: profile_join_key(pd.DataFrame(), c) for c in cols}
    avail = pq.read_schema(parts[0]).names
    existing_cols = [c for c in cols if c in avail]
    frames = [pq.read_table(p, columns=existing_cols).to_pandas() for p in parts]
    combined = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return {c: profile_join_key(combined, c) for c in cols}


def run_integration_pipeline(cfg: IntegrationPipelineConfig) -> dict[str, Any]:
    """Execute bounded-RAM join-key analysis, tender/AOC integration, and staged entity resolution."""
    out_root = cfg.integrated_root
    out_root.mkdir(parents=True, exist_ok=True)
    staging_db = out_root / "_integration_staging.sqlite"
    company_db = out_root / "_company_index.sqlite"
    can_resume_staging = (
        cfg.resume_from_staging
        and staging_db.exists()
        and staging_db.stat().st_size > 0
        and list((out_root / "integrated_tenders").glob("part_*.parquet"))
    )

    dirs_to_clear = []
    aoc_ckpt_path = out_root / "_aoc_checkpoint.json"
    aoc_ckpt: dict[str, Any] = {}
    if can_resume_staging and aoc_ckpt_path.exists():
        try:
            aoc_ckpt = json.loads(aoc_ckpt_path.read_text(encoding="utf-8"))
        except Exception:
            aoc_ckpt = {}

    if not aoc_ckpt:
        dirs_to_clear.extend(["award_records", "unmatched_awards", "bidder_participation", "unmatched_bidders"])
        if aoc_ckpt_path.exists():
            aoc_ckpt_path.unlink(missing_ok=True)
    if not can_resume_staging:
        dirs_to_clear.extend(["integrated_tenders", "unmatched_tenders", "company_profiles"])
    for sub in dirs_to_clear:
        _clear_parquet_dir(out_root / sub)

    tenders_dir = cfg.clean_root / "tenders"
    tender_details_dir = cfg.clean_root / "tender_details"
    aoc_tenders_dir = cfg.clean_root / "aoc_tenders"
    aoc_details_dir = cfg.clean_root / "aoc_details"
    companies_dir = cfg.clean_root / "registered_companies"

    if aoc_ckpt.get("join_key_profiles"):
        join_key_profiles = aoc_ckpt["join_key_profiles"]
    else:
        join_key_profiles = {
            "tenders": _profile_key_from_parts(tenders_dir, ["internal_id", "tender_id", "reference_number"]),
            "tender_details": _profile_key_from_parts(
                tender_details_dir, ["internal_id", "tender_id", "tender_reference_number"]
            ),
            "aoc_tenders": _profile_key_from_parts(aoc_tenders_dir, ["internal_id", "tender_id", "ref_no"]),
            "aoc_details": _profile_key_from_parts(aoc_details_dir, ["internal_id", "tender_id", "tender_ref_no"]),
        }

    if staging_db.exists() and not can_resume_staging:
        staging_db.unlink()
    conn = sqlite3.connect(str(staging_db))
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA cache_size=-524288")
    conn.execute("PRAGMA temp_store=MEMORY")

    tender_stats = {"integrated_rows": 0, "unmatched_rows": 0, "conflicts": 0}
    aoc_stats = {"integrated_rows": 0, "unmatched_rows": 0, "conflicts": 0}
    outputs_written = {
        "integrated_tenders": 0,
        "unmatched_tenders": 0,
        "award_records": 0,
        "unmatched_awards": 0,
        "bidder_participation": 0,
        "unmatched_bidders": 0,
        "company_profiles": 0,
    }
    resolution_counter: Counter[str] = Counter()
    cross_link_matches = 0
    known_tender_ids: set[str] = set()

    comp_index: Optional[DiskBackedCompanyResolutionIndex] = None
    try:
        if can_resume_staging:
            td_cols = [r[1] for r in conn.execute("PRAGMA table_info(td_lookup)").fetchall()]
            ad_cols = [r[1] for r in conn.execute("PRAGMA table_info(ad_lookup)").fetchall()]
            for part in sorted((out_root / "integrated_tenders").glob("part_*.parquet")):
                df_t = pq.read_table(part, columns=["tender_id"]).to_pandas()
                tender_stats["integrated_rows"] += len(df_t)
                outputs_written["integrated_tenders"] += len(df_t)
                known_tender_ids.update(df_t["tender_id"].dropna().astype(str).tolist())
            for part in sorted((out_root / "unmatched_tenders").glob("part_*.parquet")):
                df_u = pq.read_table(part, columns=["tender_id"]).to_pandas()
                tender_stats["unmatched_rows"] += len(df_u)
                outputs_written["unmatched_tenders"] += len(df_u)
                known_tender_ids.update(df_u["tender_id"].dropna().astype(str).tolist())
            logger.info(
                "Resumed Stage 3.4 from staging SQLite: known_tenders=%d integrated=%d unmatched=%d",
                len(known_tender_ids),
                tender_stats["integrated_rows"],
                tender_stats["unmatched_rows"],
            )
        else:
            # 1. Index tender_details & aoc_details in SQLite (excluding details_json_raw to keep disk/RAM lean)
            td_cols, _ = _index_details_in_sqlite(
                tender_details_dir, conn, "td_lookup", drop_cols=("details_json_raw",)
            )
            ad_cols, _ = _index_details_in_sqlite(
                aoc_details_dir, conn, "ad_lookup", drop_cols=("details_json_raw",)
            )

            # 2. Stream & integrate tenders <-> tender_details part-by-part
            t_parts = sorted(tenders_dir.glob("part_*.parquet")) if tenders_dir.exists() else []
            int_t_idx = 0
            unm_t_idx = 0
            for idx_p, part in enumerate(t_parts, start=1):
                t_df = pq.read_table(part).to_pandas()
                if t_df.empty:
                    continue
                if "tender_id" in t_df.columns:
                    known_tender_ids.update(t_df["tender_id"].dropna().astype(str).tolist())

                if not td_cols:
                    unm_t_idx += 1
                    outputs_written["unmatched_tenders"] += _write_parquet(
                        t_df, out_root / "unmatched_tenders" / f"part_{unm_t_idx:06d}.parquet"
                    )
                    tender_stats["unmatched_rows"] += len(t_df)
                    continue

                iids = [str(v) for v in t_df["internal_id"].dropna().unique()]
                td_rows: list[tuple[Any, ...]] = []
                for idx in range(0, len(iids), 900):
                    chunk = iids[idx : idx + 900]
                    ph = ",".join("?" for _ in chunk)
                    td_rows.extend(
                        conn.execute(f"SELECT * FROM td_lookup WHERE internal_id IN ({ph})", chunk).fetchall()
                    )
                td_df = pd.DataFrame(td_rows, columns=td_cols) if td_rows else pd.DataFrame(columns=td_cols)
                if not td_df.empty:
                    for num_col in ("emd_amount", "tender_fee_amount"):
                        if num_col in td_df.columns:
                            td_df[num_col] = pd.to_numeric(td_df[num_col], errors="coerce")

                int_df, unm_df, st = integrate_tender_tables(t_df, td_df)
                tender_stats["integrated_rows"] += st["integrated_rows"]
                tender_stats["unmatched_rows"] += st["unmatched_rows"]
                tender_stats["conflicts"] += st["conflicts"]

                if not int_df.empty:
                    int_t_idx += 1
                    outputs_written["integrated_tenders"] += _write_parquet(
                        int_df, out_root / "integrated_tenders" / f"part_{int_t_idx:06d}.parquet"
                    )
                if not unm_df.empty:
                    unm_t_idx += 1
                    outputs_written["unmatched_tenders"] += _write_parquet(
                        unm_df, out_root / "unmatched_tenders" / f"part_{unm_t_idx:06d}.parquet"
                    )
                if idx_p % 20 == 0 or idx_p == len(t_parts):
                    logger.info(
                        "Integrated tenders: %d/%d parts (integrated=%d, unmatched=%d)",
                        idx_p,
                        len(t_parts),
                        tender_stats["integrated_rows"],
                        tender_stats["unmatched_rows"],
                    )

        # 3. Build or reuse disk-backed company index & copy pruned company_profiles parts
        if companies_dir.exists() and list(companies_dir.glob("part_*.parquet")):
            if can_resume_staging and company_db.exists() and list((out_root / "company_profiles").glob("part_*.parquet")):
                comp_index = DiskBackedCompanyResolutionIndex(company_db)
                outputs_written["company_profiles"] = sum(
                    int(pq.read_metadata(p).num_rows) for p in sorted((out_root / "company_profiles").glob("part_*.parquet"))
                )
            else:
                comp_index = DiskBackedCompanyResolutionIndex.build_from_parquet_dir(
                    companies_dir,
                    company_db,
                    max_rows=cfg.max_company_index_rows,
                )
                profile_cols = [
                    "cin_normalized",
                    "company_name_raw",
                    "company_name_clean",
                    "company_name_match_key",
                    "company_status",
                    "date_of_registration_iso",
                    "registered_state_clean",
                    "authorized_cap_num",
                    "paidup_capital_num",
                    "registered_office_address_clean",
                    "email_clean",
                ]
                for cp_idx, cp_part in enumerate(sorted(companies_dir.glob("part_*.parquet")), start=1):
                    cdf = pq.read_table(cp_part, columns=profile_cols).to_pandas()
                    outputs_written["company_profiles"] += _write_parquet(
                        cdf, out_root / "company_profiles" / f"part_{cp_idx:06d}.parquet"
                    )

        # 4. Stream & integrate aoc_tenders <-> aoc_details + resolve selected bidders part-by-part
        a_parts = sorted(aoc_tenders_dir.glob("part_*.parquet")) if aoc_tenders_dir.exists() else []
        completed_aoc_parts: set[str] = set(aoc_ckpt.get("completed_parts", []))
        if aoc_ckpt:
            aoc_stats = aoc_ckpt.get("aoc_stats", aoc_stats)
            for k in ("award_records", "unmatched_awards", "bidder_participation", "unmatched_bidders"):
                outputs_written[k] = int(aoc_ckpt.get("outputs_written", {}).get(k, 0))
            resolution_counter.update(aoc_ckpt.get("resolution_counter", {}))
            cross_link_matches = int(aoc_ckpt.get("cross_link_matches", 0))
            if completed_aoc_parts:
                logger.info(
                    "Resuming AOC loop from %d/%d completed parts (awards=%d)",
                    len(completed_aoc_parts),
                    len(a_parts),
                    outputs_written["award_records"],
                )

        for idx_a, part in enumerate(a_parts, start=1):
            if part.name in completed_aoc_parts:
                continue
            a_df = pq.read_table(part).to_pandas()
            if a_df.empty:
                completed_aoc_parts.add(part.name)
                continue

            if not ad_cols:
                outputs_written["unmatched_awards"] += _write_parquet(
                    a_df, out_root / "unmatched_awards" / part.name
                )
                aoc_stats["unmatched_rows"] += len(a_df)
                completed_aoc_parts.add(part.name)
                _save_json(
                    aoc_ckpt_path,
                    {
                        "completed_parts": sorted(completed_aoc_parts),
                        "aoc_stats": aoc_stats,
                        "outputs_written": outputs_written,
                        "resolution_counter": dict(resolution_counter),
                        "cross_link_matches": cross_link_matches,
                        "join_key_profiles": join_key_profiles,
                    },
                )
                continue

            iids = [str(v) for v in a_df["internal_id"].dropna().unique()]
            ad_rows: list[tuple[Any, ...]] = []
            for idx in range(0, len(iids), 900):
                chunk = iids[idx : idx + 900]
                ph = ",".join("?" for _ in chunk)
                ad_rows.extend(
                    conn.execute(f"SELECT * FROM ad_lookup WHERE internal_id IN ({ph})", chunk).fetchall()
                )
            ad_df = pd.DataFrame(ad_rows, columns=ad_cols) if ad_rows else pd.DataFrame(columns=ad_cols)
            if not ad_df.empty:
                for num_col in ("contract_value_amount", "number_of_bids_received"):
                    if num_col in ad_df.columns:
                        ad_df[num_col] = pd.to_numeric(ad_df[num_col], errors="coerce")

            int_df, unm_df, st = integrate_aoc_tables(a_df, ad_df)
            aoc_stats["integrated_rows"] += st["integrated_rows"]
            aoc_stats["unmatched_rows"] += st["unmatched_rows"]
            aoc_stats["conflicts"] += st["conflicts"]

            if not unm_df.empty:
                outputs_written["unmatched_awards"] += _write_parquet(
                    unm_df, out_root / "unmatched_awards" / part.name
                )

            if not int_df.empty:
                if known_tender_ids and "tender_id" in int_df.columns:
                    int_df["matched_tender_listing"] = int_df["tender_id"].astype(str).isin(known_tender_ids)
                    cross_link_matches += int(int_df["matched_tender_listing"].sum())

                if comp_index is not None:
                    resolved_cols = resolve_bidders_dataframe(int_df, index=comp_index)
                    int_df = pd.concat([int_df.reset_index(drop=True), resolved_cols], axis=1)
                    resolution_counter.update(int_df["resolution_status"].tolist())

                    bidder_cols = [
                        c
                        for c in (
                            "internal_id",
                            "tender_id",
                            "org_name_clean",
                            "organisation_name",
                            "aoc_date_iso",
                            "contract_date_iso",
                            "contract_value_amount",
                            "number_of_bids_received",
                            "selected_bidder_name_raw",
                            "selected_bidder_name_clean",
                            "selected_bidder_match_key",
                            "selected_bidder_address",
                            "matched_cin",
                            "matched_company_name_raw",
                            "match_method",
                            "match_confidence",
                            "resolution_status",
                            "match_evidence",
                        )
                        if c in int_df.columns
                    ]
                    bp_df = int_df[bidder_cols].copy()
                    outputs_written["bidder_participation"] += _write_parquet(
                        bp_df, out_root / "bidder_participation" / part.name
                    )
                    unm_b_df = bp_df[bp_df["resolution_status"] != "resolved"].copy()
                    if not unm_b_df.empty:
                        outputs_written["unmatched_bidders"] += _write_parquet(
                            unm_b_df, out_root / "unmatched_bidders" / part.name
                        )

                outputs_written["award_records"] += _write_parquet(
                    int_df, out_root / "award_records" / part.name
                )

            completed_aoc_parts.add(part.name)
            _save_json(
                aoc_ckpt_path,
                {
                    "completed_parts": sorted(completed_aoc_parts),
                    "aoc_stats": aoc_stats,
                    "outputs_written": outputs_written,
                    "resolution_counter": dict(resolution_counter),
                    "cross_link_matches": cross_link_matches,
                    "join_key_profiles": join_key_profiles,
                },
            )
            if idx_a % 5 == 0 or idx_a == len(a_parts):
                logger.info(
                    "Integrated AOC + entity resolution: %d/%d parts (awards=%d, resolved_counts=%s)",
                    idx_a,
                    len(a_parts),
                    outputs_written["award_records"],
                    dict(resolution_counter),
                )
    finally:
        conn.close()
        if comp_index is not None:
            comp_index.close()

    report = {
        "join_key_investigation": {"key_profiles": join_key_profiles},
        "tender_integration": tender_stats,
        "aoc_integration": aoc_stats,
        "cross_stage_tender_id_matches": cross_link_matches,
        "entity_resolution_summary": dict(resolution_counter),
        "outputs_row_counts": outputs_written,
    }
    _save_json(out_root / "_integration_report.json", report)
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Stage 3.4 tender/AOC integration and entity resolution.")
    parser.add_argument("--max-company-index-rows", type=int, default=None)
    parser.add_argument("--resume-from-staging", action="store_true")
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = parse_args()
    cfg = IntegrationPipelineConfig(
        max_company_index_rows=args.max_company_index_rows,
        resume_from_staging=args.resume_from_staging,
    )
    report = run_integration_pipeline(cfg)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
