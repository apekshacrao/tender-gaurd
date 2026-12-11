# Owner: Vishal | Module: Bidder Feature Engineering
"""Stage 3.5.2 & 3.5.3: Award-behaviour, concentration, rotation, and tender-level features."""

from __future__ import annotations

import pandas as pd

from app.modules.bidder.pipeline.participation_features import _canonical_bidder_key


def compute_award_behaviour_features(awards_df: pd.DataFrame) -> pd.DataFrame:
    """Compute evidence-linked winner concentration, consecutive wins, and low-bid patterns."""
    if awards_df.empty:
        return pd.DataFrame(
            columns=[
                "bidder_entity_key",
                "max_org_award_count",
                "top_org_award_share",
                "max_consecutive_org_wins",
                "low_bid_count_awards",
                "low_bid_count_share",
                "single_bidder_awards",
                "org_rotation_partner_count",
            ]
        )

    df = awards_df.copy()
    df["bidder_entity_key"] = _canonical_bidder_key(df)
    df = df[df["bidder_entity_key"].notna()].copy()
    if df.empty:
        return pd.DataFrame()

    org_col = "organisation_name" if "organisation_name" in df.columns else "org_name_clean"
    date_col = "contract_date_iso" if "contract_date_iso" in df.columns else "aoc_date_iso"
    df["_sort_dt"] = pd.to_datetime(df.get(date_col), errors="coerce", utc=True)

    df["_entity_key"] = df["bidder_entity_key"].astype(str)
    # Track consecutive wins and winner rotation per organisation chronologically via sorted single pass
    consecutive_max: dict[str, int] = {}
    rotation_partners: dict[str, set[str]] = {}
    if org_col in df.columns:
        org_df = df.dropna(subset=[org_col])[[org_col, "_entity_key", "_sort_dt"]].sort_values(
            [org_col, "_sort_dt"], kind="mergesort"
        )
        prev_org: object = object()
        prev_w: str | None = None
        streak = 0
        for org_val, w in zip(org_df[org_col].tolist(), org_df["_entity_key"].tolist()):
            if org_val != prev_org:
                prev_org = org_val
                prev_w = w
                streak = 1
            else:
                if w == prev_w:
                    streak += 1
                else:
                    if prev_w is not None:
                        rotation_partners.setdefault(w, set()).add(prev_w)
                        rotation_partners.setdefault(prev_w, set()).add(w)
                    streak = 1
                prev_w = w
            if streak > consecutive_max.get(w, 0):
                consecutive_max[w] = streak

    total_series = df.groupby("_entity_key", sort=True).size().astype(int)

    if org_col in df.columns:
        org_counts = (
            df.dropna(subset=[org_col])
            .groupby(["_entity_key", org_col], sort=False)
            .size()
            .groupby(level=0)
            .max()
        )
    else:
        org_counts = pd.Series(dtype="int64")

    bids_series = pd.to_numeric(df.get("number_of_bids_received"), errors="coerce")
    df["_bids_valid"] = bids_series.notna().astype(int)
    df["_is_low_bid"] = (bids_series.notna() & (bids_series <= 2)).astype(int)
    df["_is_single_bid"] = (bids_series.notna() & (bids_series == 1)).astype(int)
    bid_agg = df.groupby("_entity_key", sort=False)[["_bids_valid", "_is_low_bid", "_is_single_bid"]].sum()

    out = pd.DataFrame({"bidder_entity_key": total_series.index})
    out["total_awards"] = total_series.values
    out["max_org_award_count"] = out["bidder_entity_key"].map(org_counts).fillna(0).astype(int)
    out["top_org_award_share"] = (out["max_org_award_count"] / out["total_awards"]).round(4)
    out.loc[out["max_org_award_count"] == 0, "top_org_award_share"] = None

    out["max_consecutive_org_wins"] = [
        int(consecutive_max.get(k, 1 if m else 0))
        for k, m in zip(out["bidder_entity_key"], out["max_org_award_count"])
    ]
    out["low_bid_count_awards"] = out["bidder_entity_key"].map(bid_agg["_is_low_bid"]).fillna(0).astype(int)
    valid_cnt = out["bidder_entity_key"].map(bid_agg["_bids_valid"]).fillna(0).astype("float64")
    out["low_bid_count_share"] = (
        out["low_bid_count_awards"].astype("float64") / valid_cnt.replace(0.0, float("nan"))
    ).round(4)
    out["single_bidder_awards"] = out["bidder_entity_key"].map(bid_agg["_is_single_bid"]).fillna(0).astype(int)
    out["org_rotation_partner_count"] = [len(rotation_partners.get(k, ())) for k in out["bidder_entity_key"]]
    return out.drop(columns=["total_awards"]).reset_index(drop=True)


def compute_tender_level_features(
    awards_df: pd.DataFrame, integrated_tenders_df: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Compute tender-level features without fabricating bid spreads or missing estimates."""
    if awards_df.empty:
        return pd.DataFrame(
            columns=[
                "internal_id",
                "tender_id",
                "organisation_name",
                "tender_type",
                "award_amount",
                "number_of_bids_received",
                "is_low_competition",
                "tender_duration_days",
                "award_delay_days",
                "matched_tender_emd_amount",
                "award_to_emd_ratio",
            ]
        )

    df = awards_df.copy()
    emd_lookup: dict[str, float] = {}
    duration_lookup: dict[str, float] = {}
    if integrated_tenders_df is not None and not integrated_tenders_df.empty and "tender_id" in integrated_tenders_df.columns:
        tdf = integrated_tenders_df.copy()
        if "emd_amount" in tdf.columns:
            for tid, emd in zip(tdf["tender_id"], pd.to_numeric(tdf["emd_amount"], errors="coerce")):
                if pd.notna(tid) and pd.notna(emd) and emd > 0:
                    emd_lookup[str(tid)] = float(emd)
        if "bid_submission_start_iso" in tdf.columns and "bid_submission_end_iso" in tdf.columns:
            s_dt = pd.to_datetime(tdf["bid_submission_start_iso"], errors="coerce", utc=True)
            e_dt = pd.to_datetime(tdf["bid_submission_end_iso"], errors="coerce", utc=True)
            dur = (e_dt - s_dt).dt.total_seconds() / 86400.0
            for tid, dval in zip(tdf["tender_id"], dur):
                if pd.notna(tid) and pd.notna(dval) and dval >= 0:
                    duration_lookup[str(tid)] = round(float(dval), 2)

    pub_dt = pd.to_datetime(df.get("published_date_iso"), errors="coerce", utc=True)
    contract_dt = pd.to_datetime(df.get("contract_date_iso"), errors="coerce", utc=True)
    delay_days = ((contract_dt - pub_dt).dt.total_seconds() / 86400.0).where(lambda s: s >= 0).round(2)

    tid_series = df["tender_id"].astype("string") if "tender_id" in df.columns else pd.Series([pd.NA] * len(df), dtype="string")
    award_amt = pd.to_numeric(df.get("contract_value_amount"), errors="coerce")
    bids_cnt = pd.to_numeric(df.get("number_of_bids_received"), errors="coerce").astype("Int64")
    emd_vals = tid_series.map(emd_lookup).astype("float64")
    dur_vals = tid_series.map(duration_lookup).astype("float64")
    ratio_vals = (award_amt.astype("float64") / emd_vals.replace(0.0, float("nan"))).round(4)

    org_series = df["organisation_name"] if "organisation_name" in df.columns else pd.Series([None] * len(df))
    if "org_name_clean" in df.columns:
        org_series = org_series.fillna(df["org_name_clean"])

    is_low_comp = pd.Series([None] * len(df), dtype="object")
    valid_bids_mask = bids_cnt.notna()
    is_low_comp.loc[valid_bids_mask] = (bids_cnt.loc[valid_bids_mask] <= 2).astype(bool)

    return pd.DataFrame(
        {
            "internal_id": df.get("internal_id"),
            "tender_id": tid_series.where(tid_series.notna(), None),
            "organisation_name": org_series,
            "tender_type": df.get("tender_type"),
            "award_amount": award_amt,
            "number_of_bids_received": bids_cnt,
            "is_low_competition": is_low_comp,
            "tender_duration_days": dur_vals,
            "award_delay_days": delay_days,
            "matched_tender_emd_amount": emd_vals,
            "award_to_emd_ratio": ratio_vals,
        }
    )
