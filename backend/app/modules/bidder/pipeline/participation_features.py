# Owner: Vishal | Module: Bidder Feature Engineering
"""Stage 3.5.1: Evidence-linked bidder participation & contract-volume features."""

from __future__ import annotations

from typing import Optional
import pandas as pd


def _canonical_bidder_key(df: pd.DataFrame) -> pd.Series:
    """Resolve stable bidder grouping key: matched CIN if resolved, else normalized bidder key."""
    cin = df["matched_cin"] if "matched_cin" in df.columns else pd.Series([None] * len(df))
    mkey = (
        df["selected_bidder_match_key"]
        if "selected_bidder_match_key" in df.columns
        else pd.Series([None] * len(df))
    )
    raw = (
        df["selected_bidder_name_clean"]
        if "selected_bidder_name_clean" in df.columns
        else pd.Series([None] * len(df))
    )
    resolved_cin = cin.where(df.get("resolution_status", pd.Series(["unresolved"] * len(df))) == "resolved")
    return resolved_cin.fillna(mkey).fillna(raw)


def compute_bidder_participation_features(
    awards_df: pd.DataFrame,
    reference_date: Optional[str] = None,
    recent_window_days: int = 365,
) -> pd.DataFrame:
    """Compute bidder participation & award-value aggregations from award records.

    Note: `tenders_aoc` records only selected/winning bidders (not losing bidders), so
    `historical_award_rate` is intentionally left `None` when total bids participated
    cannot be observed independently.
    """
    if awards_df.empty:
        return pd.DataFrame(
            columns=[
                "bidder_entity_key",
                "matched_cin",
                "bidder_display_name",
                "awards_received_count",
                "observed_tenders_count",
                "historical_award_rate",
                "unique_organisations_count",
                "unique_categories_count",
                "total_awarded_value",
                "avg_contract_value",
                "median_contract_value",
                "recent_awards_count",
                "first_award_date_iso",
                "last_award_date_iso",
                "source_record_count",
            ]
        )

    df = awards_df.copy()
    df["bidder_entity_key"] = _canonical_bidder_key(df)
    df = df[df["bidder_entity_key"].notna()].copy()
    if df.empty:
        return pd.DataFrame()

    date_col = "contract_date_iso" if "contract_date_iso" in df.columns else "aoc_date_iso"
    parsed_dates = pd.to_datetime(df.get(date_col), errors="coerce", utc=True)
    df["_event_dt"] = parsed_dates

    ref_ts = (
        pd.to_datetime(reference_date, utc=True)
        if reference_date
        else (parsed_dates.max() if parsed_dates.notna().any() else pd.Timestamp.now(tz="UTC"))
    )
    cutoff_ts = ref_ts - pd.Timedelta(days=recent_window_days)
    df["_is_recent"] = df["_event_dt"].notna() & (df["_event_dt"] >= cutoff_ts)

    org_col = "organisation_name" if "organisation_name" in df.columns else "org_name_clean"
    cat_col = "tender_type" if "tender_type" in df.columns else None

    df["_entity_key"] = df["bidder_entity_key"].astype(str)
    df["_val"] = pd.to_numeric(df.get("contract_value_amount"), errors="coerce")
    df["_recent_int"] = df["_is_recent"].astype(int)
    if "matched_cin" not in df.columns:
        df["matched_cin"] = None
    if "selected_bidder_name_clean" not in df.columns:
        df["selected_bidder_name_clean"] = None
    if "tender_id" not in df.columns:
        df["tender_id"] = None

    grouped = df.groupby("_entity_key", sort=True)
    agg = pd.DataFrame(
        {
            "bidder_entity_key": grouped["_entity_key"].first(),
            "matched_cin": grouped["matched_cin"].first(),
            "bidder_display_name": grouped["selected_bidder_name_clean"].first(),
            "awards_received_count": grouped.size().astype(int),
            "observed_tenders_count": grouped["tender_id"].nunique(dropna=True).astype(int),
            "historical_award_rate": None,
            "unique_organisations_count": (
                grouped[org_col].nunique(dropna=True).astype(int) if org_col in df.columns else 0
            ),
            "unique_categories_count": (
                grouped[cat_col].nunique(dropna=True).astype(int) if cat_col and cat_col in df.columns else 0
            ),
            "total_awarded_value": grouped["_val"].sum(min_count=1),
            "avg_contract_value": grouped["_val"].mean(),
            "median_contract_value": grouped["_val"].median(),
            "recent_awards_count": grouped["_recent_int"].sum().astype(int),
            "_min_dt": grouped["_event_dt"].min(),
            "_max_dt": grouped["_event_dt"].max(),
            "source_record_count": grouped.size().astype(int),
        }
    ).reset_index(drop=True)

    agg["bidder_display_name"] = agg["bidder_display_name"].fillna(agg["bidder_entity_key"])
    # Preserve fallback count when tender_id was entirely null for an entity
    if "tender_id" in df.columns:
        no_tid_mask = agg["observed_tenders_count"] == 0
        agg.loc[no_tid_mask, "observed_tenders_count"] = agg.loc[no_tid_mask, "awards_received_count"]
    agg["first_award_date_iso"] = agg["_min_dt"].apply(lambda v: v.isoformat() if pd.notna(v) else None)
    agg["last_award_date_iso"] = agg["_max_dt"].apply(lambda v: v.isoformat() if pd.notna(v) else None)
    agg = agg.drop(columns=["_min_dt", "_max_dt"])
    return agg
