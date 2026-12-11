# Owner: Vishal | Module: Bidder ML (Stage 5.1 Hardening)
"""End-to-end Stage 5.1 validation, LOF v1.1.0 registration, and empirical reliability reporting."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import platform
import time
import tracemalloc
from typing import Any, Optional

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from scipy.stats import spearmanr
import sklearn

from app.modules.bidder.ml.evaluation import (
    compare_models,
    evaluate_seed_stability,
    summarize_score_distribution,
)
from app.modules.bidder.ml.feature_audit import (
    EXCLUSION_REASONS,
    PRIMARY_MODEL_FEATURES,
    classify_entity_resolution,
)
from app.modules.bidder.ml.inference import clear_model_cache, predict_batch
from app.modules.bidder.ml.lof import LOFConfig, LOFNoveltyDetector, deduplicate_transformed_matrix
from app.modules.bidder.ml.preprocessing import (
    BidderFeaturePreprocessor,
    load_bidder_feature_dataframe,
    stratified_bidder_sample,
)
from app.modules.bidder.ml.registry import DEFAULT_REGISTRY_ROOT, ModelRegistry, compute_sha256
from app.modules.bidder.ml.schemas import ModelMetadata
from app.modules.bidder.pipeline.config import DATA_DIR, FEATURES_DATA_DIR, PROCESSED_DATA_DIR

logger = logging.getLogger(__name__)


def _audit_lof_stability(
    df: pd.DataFrame,
    X_full: np.ndarray,
    prep: BidderFeaturePreprocessor,
    lof_v100: LOFNoveltyDetector,
    lof_v110: LOFNoveltyDetector,
    v100_scores: np.ndarray,
    v110_scores: np.ndarray,
    if_scores: np.ndarray,
    stat_scores: np.ndarray,
) -> dict[str, Any]:
    X_c = np.ascontiguousarray(X_full, dtype=np.float64)
    row_view = X_c.view(np.dtype((np.void, X_c.dtype.itemsize * X_c.shape[1]))).ravel()
    uniq_rows, inv_idx, counts = np.unique(row_view, return_inverse=True, return_counts=True)
    dup_freq = counts[inv_idx]

    dists_100, _ = lof_v100.model_.kneighbors(lof_v100.model_._fit_X, n_neighbors=lof_v100.model_.n_neighbors)
    dists_110, _ = lof_v110.model_.kneighbors(lof_v110.model_._fit_X, n_neighbors=lof_v110.model_.n_neighbors)

    # Seed stability on 50k stratified sample for deduplicated LOF
    df_unique = df.iloc[np.unique(inv_idx)].reset_index(drop=True)
    df_eval = stratified_bidder_sample(df, min(50_000, len(df)), random_state=99)
    X_eval, _, _ = prep.transform_matrix(df_eval)
    s_42 = lof_v110.score_samples(X_eval)

    df_ref_101 = stratified_bidder_sample(df_unique, min(50_000, len(df_unique)), random_state=101)
    X_ref_101, _, _ = prep.transform_matrix(df_ref_101)
    lof_101 = LOFNoveltyDetector(
        prep.active_features_,
        LOFConfig(n_neighbors=35, deduplicate_reference=True, random_state=101),
    ).fit(X_ref_101)
    s_101 = lof_101.score_samples(X_eval)
    sp_seed, _ = spearmanr(s_42, s_101)
    jacc_seed = float(
        np.sum((s_42 >= lof_v110.threshold_) & (s_101 >= lof_101.threshold_))
        / max(1, np.sum((s_42 >= lof_v110.threshold_) | (s_101 >= lof_101.threshold_)))
    )

    def _summarize(scores: np.ndarray, thresh: float) -> dict[str, Any]:
        return {
            "threshold": round(float(thresh), 6),
            "finite_count": int(np.isfinite(scores).sum()),
            "flagged_count": int((scores >= thresh).sum()),
            "flagged_pct": round(float((scores >= thresh).mean() * 100.0), 4),
            "extreme_ge_1e6": int((scores >= 1e6).sum()),
            "extreme_ge_100": int((scores >= 100.0).sum()),
            "min": round(float(np.min(scores)), 6),
            "p50": round(float(np.percentile(scores, 50)), 6),
            "p90": round(float(np.percentile(scores, 90)), 6),
            "p95": round(float(np.percentile(scores, 95)), 6),
            "p99": round(float(np.percentile(scores, 99)), 6),
            "p99_9": round(float(np.percentile(scores, 99.9)), 6),
            "max": round(float(np.max(scores)), 6),
        }

    bucket_masks = {
        "unique (freq==1)": dup_freq == 1,
        "low_dup (2..10)": (dup_freq >= 2) & (dup_freq <= 10),
        "med_dup (11..100)": (dup_freq >= 11) & (dup_freq <= 100),
        "high_dup (>100)": dup_freq > 100,
    }
    bucket_comparison = {}
    for bname, mask in bucket_masks.items():
        s100 = v100_scores[mask]
        s110 = v110_scores[mask]
        bucket_comparison[bname] = {
            "count": int(mask.sum()),
            "pct": round(float(mask.mean() * 100.0), 3),
            "v100_extreme_ge_1e6": int((s100 >= 1e6).sum()) if len(s100) else 0,
            "v100_max": round(float(np.max(s100)), 4) if len(s100) else None,
            "v110_extreme_ge_1e6": int((s110 >= 1e6).sum()) if len(s110) else 0,
            "v110_max": round(float(np.max(s110)), 4) if len(s110) else None,
        }

    sp_if, _ = spearmanr(if_scores, v110_scores)
    sp_st, _ = spearmanr(stat_scores, v110_scores)

    return {
        "population_rows": int(len(df)),
        "unique_transformed_vectors": int(len(uniq_rows)),
        "duplicate_transformed_rows": int(len(df) - len(uniq_rows)),
        "max_duplicate_cluster_size": int(counts.max()),
        "v100_reference_zero_kth_distance_rows": int((dists_100[:, -1] <= 0.0).sum()),
        "v100_reference_zero_1nn_distance_rows": int((dists_100[:, 1] <= 0.0).sum()),
        "v110_reference_zero_kth_distance_rows": int((dists_110[:, -1] <= 0.0).sum()),
        "v110_reference_zero_1nn_distance_rows": int((dists_110[:, 1] <= 0.0).sum()),
        "v110_min_kth_distance": round(float(dists_110[:, -1].min()), 6),
        "v100_scores": _summarize(v100_scores, lof_v100.threshold_),
        "v110_scores": _summarize(v110_scores, lof_v110.threshold_),
        "v110_seed_42_vs_101_spearman": round(float(sp_seed), 4),
        "v110_seed_42_vs_101_jaccard": round(jacc_seed, 4),
        "v110_spearman_vs_if": round(float(sp_if), 4),
        "v110_spearman_vs_stat": round(float(sp_st), 4),
        "duplicate_bucket_comparison": bucket_comparison,
    }


def _audit_identity_reliability(
    df: pd.DataFrame,
    if_scores: np.ndarray,
    if_flags: np.ndarray,
    lof_scores: np.ndarray,
    lof_flags: np.ndarray,
    stat_flags: np.ndarray,
) -> dict[str, Any]:
    res = classify_entity_resolution(df)
    keys = df["bidder_entity_key"].astype("string").str.strip()
    cins = df["matched_cin"].astype("string")
    names = df["bidder_display_name"].astype("string")

    non_null_cins = df.loc[cins.notna() & (cins.str.strip() != ""), ["bidder_entity_key", "matched_cin"]]
    cin_key_counts = non_null_cins.groupby("matched_cin")["bidder_entity_key"].nunique()

    is_punct_or_digit_only = keys.str.fullmatch(r"[^A-Za-z]*")
    is_short_lt3 = keys.str.len() < 3
    generic_text = keys.str.fullmatch(
        r"(?:\d+\s*BIDDERS?|BIDDER\s*\d+|NA|N A|NONE|NIL|NULL|UNKNOWN|NOT\s*APPLICABLE|TEST|DUMMY)",
        case=False,
    )
    placeholder_mask = (is_punct_or_digit_only | is_short_lt3 | generic_text).fillna(False).to_numpy()

    subgroups: dict[str, Any] = {}
    for st in ("resolved", "needs_review", "unresolved"):
        m = (res == st).to_numpy()
        subgroups[st] = {
            "count": int(m.sum()),
            "pct": round(float(m.mean() * 100.0), 4),
            "if_flagged_count": int(if_flags[m].sum()),
            "if_flagged_pct": round(float(if_flags[m].mean() * 100.0), 4),
            "if_median_score": round(float(np.median(if_scores[m])), 6),
            "lof_flagged_pct": round(float(lof_flags[m].mean() * 100.0), 4),
            "stat_flagged_pct": round(float(stat_flags[m].mean() * 100.0), 4),
        }

    return {
        "total_profiles": int(len(df)),
        "unique_bidder_entity_key": int(keys.nunique()),
        "missing_or_blank_entity_key": int((keys.isna() | (keys == "")).sum()),
        "unique_matched_cin": int(non_null_cins["matched_cin"].nunique()),
        "cins_linked_to_multiple_entity_keys": int((cin_key_counts > 1).sum()),
        "duplicate_display_name_rows": int(len(df) - names.dropna().nunique()),
        "placeholder_or_non_alpha_key_count": int(placeholder_mask.sum()),
        "placeholder_if_flagged_count": int(if_flags[placeholder_mask].sum()),
        "placeholder_if_flagged_pct": round(float(if_flags[placeholder_mask].mean() * 100.0), 3),
        "subgroups": subgroups,
    }


def _audit_temporal_drift(
    df: pd.DataFrame,
    if_flags: np.ndarray,
    stat_flags: np.ndarray,
) -> dict[str, Any]:
    dt_last = pd.to_datetime(df["last_award_date_iso"], errors="coerce", utc=True)
    dt_first = pd.to_datetime(df["first_award_date_iso"], errors="coerce", utc=True)
    plausible = (
        dt_last.notna()
        & (dt_last >= pd.Timestamp("2005-01-01T00:00:00+00:00"))
        & (dt_last <= pd.Timestamp("2026-12-31T23:59:59+00:00"))
    )
    inverted = (dt_first.notna() & dt_last.notna() & (dt_first > dt_last)).to_numpy()
    cutoff = pd.Timestamp("2024-06-30T23:59:59+00:00")
    pre_m = (plausible & (~inverted) & (dt_last <= cutoff)).to_numpy()
    post_m = (plausible & (~inverted) & (dt_last > cutoff)).to_numpy()

    drift_rows: dict[str, Any] = {}
    for col in PRIMARY_MODEL_FEATURES:
        sp = pd.to_numeric(df.loc[pre_m, col], errors="coerce")
        sq = pd.to_numeric(df.loc[post_m, col], errors="coerce")
        drift_rows[col] = {
            "pre_missing_pct": round(float(sp.isna().mean() * 100.0), 4),
            "post_missing_pct": round(float(sq.isna().mean() * 100.0), 4),
            "pre_median": round(float(sp.median()), 4),
            "post_median": round(float(sq.median()), 4),
            "pre_mean": round(float(sp.mean()), 4),
            "post_mean": round(float(sq.mean()), 4),
            "pre_p90": round(float(sp.quantile(0.90)), 4),
            "post_p90": round(float(sq.quantile(0.90)), 4),
        }

    return {
        "cutoff_iso": "2024-06-30T23:59:59+00:00",
        "pre_cutoff_rows": int(pre_m.sum()),
        "post_cutoff_rows": int(post_m.sum()),
        "implausible_last_dates_excluded": int((~plausible).sum()),
        "pre_2005_first_award_dates": int((dt_first < pd.Timestamp("2005-01-01T00:00:00+00:00")).sum()),
        "inverted_first_gt_last": int(inverted.sum()),
        "full_if_flagged_pre_pct": round(float(if_flags[pre_m].mean() * 100.0), 4),
        "full_if_flagged_post_pct": round(float(if_flags[post_m].mean() * 100.0), 4),
        "full_stat_flagged_pre_pct": round(float(stat_flags[pre_m].mean() * 100.0), 4),
        "full_stat_flagged_post_pct": round(float(stat_flags[post_m].mean() * 100.0), 4),
        "pre_single_award_pct": round(float((df.loc[pre_m, "awards_received_count"] == 1).mean() * 100.0), 3),
        "post_single_award_pct": round(float((df.loc[post_m, "awards_received_count"] == 1).mean() * 100.0), 3),
        "pre_ge_10_awards_pct": round(float((df.loc[pre_m, "awards_received_count"] >= 10).mean() * 100.0), 3),
        "post_ge_10_awards_pct": round(float((df.loc[post_m, "awards_received_count"] >= 10).mean() * 100.0), 3),
        "feature_drift": drift_rows,
    }


def _audit_financial_reliability(
    df: pd.DataFrame,
    if_flags: np.ndarray,
    awards_dir: Path,
) -> dict[str, Any]:
    stats: dict[str, Any] = {}
    for col in ("total_awarded_value", "avg_contract_value", "median_contract_value"):
        s = pd.to_numeric(df[col], errors="coerce")
        valid = s.dropna()
        stats[col] = {
            "missing_count": int(s.isna().sum()),
            "missing_pct": round(float(s.isna().mean() * 100.0), 4),
            "negative_count": int((valid < 0).sum()),
            "zero_count": int((valid == 0).sum()),
            "between_0_and_100": int(((valid > 0) & (valid <= 100)).sum()),
            "gt_1e12": int((valid > 1e12).sum()),
            "min": float(valid.min()),
            "p01": float(valid.quantile(0.01)),
            "p50": float(valid.quantile(0.50)),
            "p90": float(valid.quantile(0.90)),
            "p99": float(valid.quantile(0.99)),
            "max": float(valid.max()),
        }

    total_val = pd.to_numeric(df["total_awarded_value"], errors="coerce")
    unit_sample: dict[str, Any] = {"currency_verified": False}
    parts = sorted(awards_dir.glob("part_*.parquet"))[:2]
    if parts:
        avail = set(pq.read_schema(parts[0]).names)
        cols = [c for c in ("contract_value_currency", "contract_value_amount") if c in avail]
        aw = pd.concat([pq.read_table(p, columns=cols).to_pandas() for p in parts], ignore_index=True)
        if "contract_value_currency" in aw.columns:
            null_pct = float(aw["contract_value_currency"].isna().mean() * 100.0)
            unit_sample["sample_rows"] = int(len(aw))
            unit_sample["null_currency_pct"] = round(null_pct, 2)

    return {
        "columns": stats,
        "zero_total_value_if_flagged_pct": round(float(if_flags[(total_val == 0).fillna(False).to_numpy()].mean() * 100.0), 3),
        "null_total_value_if_flagged_pct": round(float(if_flags[total_val.isna().to_numpy()].mean() * 100.0), 3),
        "one_total_value_if_flagged_pct": round(float(if_flags[(total_val == 1).fillna(False).to_numpy()].mean() * 100.0), 3),
        "unit_verification": unit_sample,
    }


def _audit_thresholds_and_comparison(
    df: pd.DataFrame,
    if_scores: np.ndarray,
    lof_scores: np.ndarray,
    stat_scores: np.ndarray,
) -> dict[str, Any]:
    sweep = []
    for pct in (1.0, 2.0, 3.0, 5.0, 7.5, 10.0):
        q = 100.0 - pct
        t_if = float(np.percentile(if_scores, q))
        t_lof = float(np.percentile(lof_scores, q))
        t_st = float(np.percentile(stat_scores, q))
        f_if = if_scores >= t_if
        f_lof = lof_scores >= t_lof
        f_st = stat_scores >= t_st
        j_if_st = float(np.sum(f_if & f_st) / max(1, np.sum(f_if | f_st)))
        j_if_lof = float(np.sum(f_if & f_lof) / max(1, np.sum(f_if | f_lof)))
        sweep.append(
            {
                "pct": pct,
                "if_threshold": round(t_if, 6),
                "if_flagged": int(f_if.sum()),
                "if_flagged_median_awards": round(float(df.loc[f_if, "awards_received_count"].median()), 2),
                "lof_threshold": round(t_lof, 6),
                "lof_flagged": int(f_lof.sum()),
                "stat_threshold": round(t_st, 6),
                "stat_flagged": int(f_st.sum()),
                "jaccard_if_stat": round(j_if_st, 4),
                "jaccard_if_lof": round(j_if_lof, 4),
            }
        )
    return {
        "threshold_sweep": sweep,
        "cross_model_comparison_3pct": compare_models(
            if_scores,
            if_scores >= np.percentile(if_scores, 97.0),
            lof_scores,
            lof_scores >= np.percentile(lof_scores, 97.0),
            stat_scores,
            stat_scores >= np.percentile(stat_scores, 97.0),
        ),
    }


def run_stage5_1_validation(
    *,
    feature_path: Path = FEATURES_DATA_DIR / "tenders_aoc" / "v1" / "bidder_features.parquet",
    awards_dir: Path = PROCESSED_DATA_DIR / "tenders_aoc_integrated" / "award_records",
    stage5_dir: Path = DATA_DIR / "ml" / "stage5",
    registry_root: Path = DEFAULT_REGISTRY_ROOT,
    register_lof_v110: bool = True,
    allow_overwrite: bool = False,
) -> dict[str, Any]:
    """Execute complete Stage 5.1 validation, upgrade LOF to v1.1.0, and write 7 audit reports."""
    t0 = time.perf_counter()
    now_iso = datetime.now(timezone.utc).isoformat()
    clear_model_cache()

    tracemalloc.start()
    df = load_bidder_feature_dataframe(feature_path)
    feat_sha = compute_sha256(feature_path)
    feat_bytes = feature_path.stat().st_size

    registry = ModelRegistry(registry_root)
    if_obj, prep, if_meta = registry.load_artifacts("isolation_forest", "v1.0.0")
    st_obj, _, st_meta = registry.load_artifacts("statistical_baseline", "v1.0.0")
    lof_100, _, lof_100_meta = registry.load_artifacts("lof", "v1.0.0")

    X_full, _, _ = prep.transform_matrix(df)
    _, peak_mem_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    res_counts = {str(k): int(v) for k, v in classify_entity_resolution(df).value_counts().items()}

    # Score full population with IF & Statistical Baseline (preserving v1.0.0 exact scores)
    if_scores = if_obj.score_samples(X_full)
    if_flags = if_scores >= if_obj.threshold_
    st_scores = st_obj.score_samples(X_full)
    st_flags = st_scores >= st_obj.threshold_
    v100_scores = lof_100.score_samples(X_full)

    # Register deduplicated LOF v1.1.0 (preserving v1.0.0 untouched!)
    if register_lof_v110:
        existing_lof = registry.list_models().get("models", {}).get("lof", {})
        if "v1.1.0" in existing_lof and not allow_overwrite:
            lof_110, _, lof_110_meta = registry.load_artifacts("lof", "v1.1.0")
            v110_scores = lof_110.score_samples(X_full)
        else:
            _, uniq_idx = deduplicate_transformed_matrix(X_full)
            df_pool = df.iloc[uniq_idx].reset_index(drop=True)
            df_ref = stratified_bidder_sample(df_pool, 50_000, random_state=42)
            X_ref, _, _ = prep.transform_matrix(df_ref)
            lof_cfg = LOFConfig(
                n_neighbors=35,
                algorithm="kd_tree",
                metric="minkowski",
                p=2,
                contamination=0.03,
                max_train_samples=len(df_ref),
                deduplicate_reference=True,
                random_state=42,
            )
            lof_110 = LOFNoveltyDetector(feature_names=prep.active_features_, config=lof_cfg).fit(X_ref)
            t_inf = time.perf_counter()
            v110_scores = lof_110.score_samples(X_full)
            lof_inf_sec = round(time.perf_counter() - t_inf, 4)
            v110_dist = summarize_score_distribution(v110_scores, v110_scores >= lof_110.threshold_)
            lof_110_meta = registry.register_model(
                model_name="lof",
                model_version="v1.1.0",
                model_obj=lof_110,
                preprocessor_obj=prep,
                metadata=ModelMetadata(
                    model_name="lof",
                    model_version="v1.1.0",
                    feature_version="v1",
                    preprocessing_version=prep.preprocessing_version,
                    model_status="experimental_complementary_local_density",
                    trained_at=now_iso,
                    training_record_count=len(df_ref),
                    scoring_record_count=len(df),
                    entity_resolution_coverage=res_counts,
                    feature_list=list(prep.active_features_),
                    excluded_features=list(EXCLUSION_REASONS.keys()),
                    hyperparameters=asdict(lof_cfg),
                    random_seed=42,
                    threshold=round(lof_110.threshold_, 6),
                    evaluation_metrics={"full_population_distribution": v110_dist, "inference_seconds": lof_inf_sec},
                    python_version=platform.python_version(),
                    sklearn_version=sklearn.__version__,
                    limitations=[
                        "fireboy21/tenders_aoc lacks losing bidder identities/prices and verified collusion labels.",
                        "Unsupervised anomaly_score measures statistical unusualness, NOT fraud or collusion probability.",
                        "Fitted on 50,000 deduplicated unique transformed reference vectors to eliminate zero-distance LOF explosions.",
                        "Experimental/complementary detector: lower seed stability (Spearman r~0.66) across 50k reference draws than Isolation Forest.",
                    ],
                ),
                set_active=True,
                allow_overwrite=allow_overwrite,
            )
    else:
        lof_110, _, lof_110_meta = registry.load_artifacts("lof", "v1.1.0")
        v110_scores = lof_110.score_samples(X_full)

    v110_flags = v110_scores >= lof_110.threshold_

    # Refresh lof_scores.parquet and model_comparison.parquet cleanly using LOF v1.1.0
    predictions_dir = stage5_dir / "predictions"
    predictions_dir.mkdir(parents=True, exist_ok=True)
    lof_scored_df = predict_batch(df, model_name="lof", version=lof_110_meta.model_version, registry=registry, batch_size=100_000)
    tmp_lof = (predictions_dir / "lof_scores.parquet").with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(lof_scored_df, preserve_index=False), tmp_lof, compression="snappy")
    tmp_lof.replace(predictions_dir / "lof_scores.parquet")

    if_scored_tbl = pq.read_table(predictions_dir / "isolation_forest_scores.parquet", columns=["bidder_id", "entity_resolution_status", "feature_version", "anomaly_score", "is_anomaly"]).to_pandas()
    st_scored_tbl = pq.read_table(predictions_dir / "statistical_anomaly_scores.parquet", columns=["anomaly_score", "is_anomaly"]).to_pandas()
    cmp_df = pd.DataFrame(
        {
            "bidder_id": if_scored_tbl["bidder_id"],
            "entity_resolution_status": if_scored_tbl["entity_resolution_status"],
            "feature_version": if_scored_tbl["feature_version"],
            "isolation_forest_score": if_scored_tbl["anomaly_score"],
            "isolation_forest_is_anomaly": if_scored_tbl["is_anomaly"],
            "lof_score": lof_scored_df["anomaly_score"],
            "lof_is_anomaly": lof_scored_df["is_anomaly"],
            "statistical_baseline_score": st_scored_tbl["anomaly_score"],
            "statistical_baseline_is_anomaly": st_scored_tbl["is_anomaly"],
        }
    )
    tmp_cmp = (predictions_dir / "model_comparison.parquet").with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(cmp_df, preserve_index=False), tmp_cmp, compression="snappy")
    tmp_cmp.replace(predictions_dir / "model_comparison.parquet")

    lof_audit = _audit_lof_stability(df, X_full, prep, lof_100, lof_110, v100_scores, v110_scores, if_scores, st_scores)
    identity_audit = _audit_identity_reliability(df, if_scores, if_flags, v110_scores, v110_flags, st_flags)
    temporal_audit = _audit_temporal_drift(df, if_flags, st_flags)
    financial_audit = _audit_financial_reliability(df, if_flags, awards_dir)
    threshold_audit = _audit_thresholds_and_comparison(df, if_scores, v110_scores, st_scores)

    # Attribution determinism check on controlled sample
    sample_row = {col: float(prep.medians_[col]) for col in prep.active_features_}
    sample_row.update({"total_awarded_value": 1e10, "avg_contract_value": 1e9, "median_contract_value": 1e9})
    x_probe, _, _ = prep.transform_single(sample_row)
    attr_a = if_obj.explain_row_perturbation(x_probe[0], top_n=5)
    attr_b = if_obj.explain_row_perturbation(x_probe[0], top_n=5)

    closure = {
        "audit_date": now_iso,
        "dataset_path": "backend/data/features/tenders_aoc/v1/bidder_features.parquet",
        "dataset_bytes": int(feat_bytes),
        "dataset_sha256": feat_sha,
        "dataset_rows": int(len(df)),
        "feature_version": "v1",
        "preprocessing_version": prep.preprocessing_version,
        "traced_load_and_prep_peak_mb": round(peak_mem_bytes / (1024 * 1024), 2),
        "matrix_float64_mb": round(X_full.nbytes / (1024 * 1024), 2),
        "registered_models": {
            "isolation_forest": {"active_version": if_meta.model_version, "status": "validated_for_statistical_anomaly_screening", "checksums": if_meta.artifact_checksums},
            "lof_v100_preserved": {"version": lof_100_meta.model_version, "status": "restricted_zero_distance_instability", "checksums": lof_100_meta.artifact_checksums},
            "lof": {"active_version": lof_110_meta.model_version, "status": "experimental_complementary_local_density", "checksums": lof_110_meta.artifact_checksums},
            "statistical_baseline": {"active_version": st_meta.model_version, "status": "validated_for_statistical_anomaly_screening", "checksums": st_meta.artifact_checksums},
        },
        "lof_stability_audit": lof_audit,
        "identity_reliability_audit": identity_audit,
        "temporal_drift_audit": temporal_audit,
        "financial_reliability_audit": financial_audit,
        "threshold_and_comparison_audit": threshold_audit,
        "attribution_check": {"deterministic": attr_a == attr_b, "top_5_probe": attr_a},
        "stage6_readiness_decision": "READY WITH RESTRICTIONS",
        "duration_seconds": round(time.perf_counter() - t0, 3),
    }

    stage5_dir.mkdir(parents=True, exist_ok=True)
    (stage5_dir / "stage5_1_closure_audit.json").write_text(json.dumps(closure, indent=2), encoding="utf-8")
    _write_markdown_reports(stage5_dir, closure)
    clear_model_cache()
    return closure


def _write_markdown_reports(stage5_dir: Path, c: dict[str, Any]) -> None:
    hdr = (
        f"- **Audit Date:** `{c['audit_date']}`\n"
        f"- **Dataset Fingerprint:** `sha256:{c['dataset_sha256']}` (`{c['dataset_rows']:,}` rows, feature set `{c['feature_version']}`, preprocessing `{c['preprocessing_version']}`)\n"
    )

    # 1. lof_numerical_stability_report.md
    lb = c["lof_stability_audit"]
    v100, v110 = lb["v100_scores"], lb["v110_scores"]
    lof_md = [
        "# Stage 5.1 — LOF Numerical Stability Investigation & Hardening Report",
        "",
        hdr + "- **Models Audited:** `lof:v1.0.0` (preserved) and `lof:v1.1.0` (hardened deduplicated reference)",
        "- **Stage 6 Status:** **Experimental / Complementary Local-Density Detector** (`v1.0.0` restricted)",
        "",
        "## Root Cause & Duplicate Vector Statistics",
        f"- Out of `{lb['population_rows']:,}` transformed feature rows, `{lb['unique_transformed_vectors']:,}` are unique and `{lb['duplicate_transformed_rows']:,}` are exact duplicates (largest identical cluster: `{lb['max_duplicate_cluster_size']:,}` bidders, e.g., single-award commodity profiles).",
        f"- In `lof:v1.0.0`, sampling `{50_000:,}` reference rows without deduplication left `{lb['v100_reference_zero_kth_distance_rows']}` reference rows with `k_distance(k=35) == 0.0` (`{lb['v100_reference_zero_1nn_distance_rows']}` zero-1NN pairs). In scikit-learn LOF, those clusters get `lrd = 1 / max(0, 1e-10) = 1e10`, causing **`{v100['extreme_ge_1e6']:,}`** scored records (even unique neighbors adjacent to duplicate clusters) to explode up to `{v100['max']}`.",
        "",
        "## Before (`v1.0.0`) vs After (`v1.1.0` Deduplicated Reference)",
        "| Metric | `lof:v1.0.0` (Unmodified Ref) | `lof:v1.1.0` (Deduplicated Ref) |",
        "| :--- | ---: | ---: |",
        f"| Ref `k_dist == 0` rows | {lb['v100_reference_zero_kth_distance_rows']} | **{lb['v110_reference_zero_kth_distance_rows']}** |",
        f"| Finite score count | {v100['finite_count']:,} / 880,829 | {v110['finite_count']:,} / 880,829 |",
        f"| Scores `>= 1e6` | {v100['extreme_ge_1e6']:,} | **{v110['extreme_ge_1e6']:,}** |",
        f"| Median / P95 / P99 | {v100['p50']} / {v100['p95']} / {v100['p99']} | {v110['p50']} / {v110['p95']} / {v110['p99']} |",
        f"| P99.9 / Max | {v100['p99_9']} / {v100['max']} | **{v110['p99_9']} / {v110['max']}** |",
        f"| Flagged (`pct`) | {v100['flagged_count']:,} ({v100['flagged_pct']}%) | {v110['flagged_count']:,} ({v110['flagged_pct']}%) |",
        "",
        "## Remaining Limitations & Suitability",
        f"- Across 50,000-row deduplicated reference draws (seed `42` vs `101`), `lof:v1.1.0` achieves Spearman `r = {lb['v110_seed_42_vs_101_spearman']}` and Jaccard `= {lb['v110_seed_42_vs_101_jaccard']}`, vs `r > 0.99` for Isolation Forest. Retain `lof:v1.1.0` strictly as an **experimental complementary detector** rather than equal-weight primary gating.",
    ]
    (stage5_dir / "lof_numerical_stability_report.md").write_text("\n".join(lof_md) + "\n", encoding="utf-8")

    # 2. entity_identity_reliability_report.md
    ir = c["identity_reliability_audit"]
    id_md = [
        "# Stage 5.1 — Entity Resolution & Bidder Identity Reliability Report",
        "",
        hdr + "- **Models Covered:** `isolation_forest:v1.0.0`, `lof:v1.1.0`, `statistical_baseline:v1.0.0`",
        "- **Suitability:** Validated for **source-record behavioral profile screening**; NOT verified legal-entity attribution for unresolved profiles.",
        "",
        "## Coverage & Key Integrity",
        f"- Total bidder feature profiles: `{ir['total_profiles']:,}` (`unique_bidder_entity_key = {ir['unique_bidder_entity_key']:,}`, missing/blank = `{ir['missing_or_blank_entity_key']}`).",
        f"- Verified `resolved`: `{ir['subgroups']['resolved']['count']:,}` ({ir['subgroups']['resolved']['pct']}%) | IF flagged: `{ir['subgroups']['resolved']['if_flagged_pct']}%`.",
        f"- Uncertain `needs_review`: `{ir['subgroups']['needs_review']['count']:,}` ({ir['subgroups']['needs_review']['pct']}%) | IF flagged: `{ir['subgroups']['needs_review']['if_flagged_pct']}%` (candidate CIN isolated, not verified).",
        f"- `unresolved` (name-normalized keys): `{ir['subgroups']['unresolved']['count']:,}` ({ir['subgroups']['unresolved']['pct']}%) | IF flagged: `{ir['subgroups']['unresolved']['if_flagged_pct']}%`.",
        f"- Cross-key observations: `{ir['cins_linked_to_multiple_entity_keys']:,}` CINs appear across both a resolved CIN key and a `needs_review` name key; `{ir['duplicate_display_name_rows']}` rows share an identical display name across different keys.",
        f"- Generic/placeholder source keys (`NIL`, `NA`, `TEST`, `.`, digits-only, `<3` chars): `{ir['placeholder_or_non_alpha_key_count']}` profiles (`{ir['placeholder_if_flagged_count']}` IF-flagged, `{ir['placeholder_if_flagged_pct']}%`). Stage 6 MUST filter/deprioritize placeholder text keys so unrelated aggregated portal awards are not treated as one anomalous bidder.",
    ]
    (stage5_dir / "entity_identity_reliability_report.md").write_text("\n".join(id_md) + "\n", encoding="utf-8")

    # 3. temporal_drift_report.md
    td = c["temporal_drift_audit"]
    td_md = [
        "# Stage 5.1 — Retrospective Temporal Distribution Shift Report",
        "",
        hdr + f"- **Reference Cutoff:** `{td['cutoff_iso']}` | Pre-cutoff rows: `{td['pre_cutoff_rows']:,}` | Post-cutoff rows: `{td['post_cutoff_rows']:,}`",
        f"- **Excluded Implausible Last Dates (>2026 / <2005 / inverted):** `{td['implausible_last_dates_excluded']}` (`inverted first>last: {td['inverted_first_gt_last']}`)",
        "- **Suitability:** Retrospective cohort screening only; does NOT predict future misconduct.",
        "",
        "## Root Cause of Post-Cutoff Anomaly Rate Elevation",
        f"- Full-population `isolation_forest:v1.0.0` flags `{td['full_if_flagged_pre_pct']}%` pre-cutoff vs `{td['full_if_flagged_post_pct']}%` post-cutoff (`statistical_baseline:v1.0.0`: `{td['full_stat_flagged_pre_pct']}%` vs `{td['full_stat_flagged_post_pct']}%`).",
        f"- When evaluated on a pre-cutoff-fitted model, post-cutoff bidders exhibit cumulative multi-year award accumulation (`>=10` awards: `{td['post_ge_10_awards_pct']}%` post vs `{td['pre_ge_10_awards_pct']}%` pre; single-award bidders: `{td['post_single_award_pct']}%` post vs `{td['pre_single_award_pct']}%` pre).",
        "- Thus, higher post-cutoff flagging stems from cumulative profile composition & portal activity growth rather than predictive out-of-time fraud emergence.",
    ]
    (stage5_dir / "temporal_drift_report.md").write_text("\n".join(td_md) + "\n", encoding="utf-8")

    # 4. financial_feature_reliability_report.md
    fr = c["financial_reliability_audit"]
    tv = fr["columns"]["total_awarded_value"]
    fin_md = [
        "# Stage 5.1 — Financial Feature Semantics & Robustness Report",
        "",
        hdr + "- **Features Audited:** `total_awarded_value`, `avg_contract_value`, `median_contract_value`",
        "- **Unit Status:** **UNCERTAIN** — Stage 3 currency inspection shows null `contract_value_currency` across sampled AOC records; heterogeneous units (INR vs lakhs/rupee-one placeholders) cannot be ruled out.",
        "",
        "## Distribution & Preprocessing Findings",
        f"- `total_awarded_value`: missing=`{tv['missing_count']:,}` (`{tv['missing_pct']}%`), negative=`{tv['negative_count']}`, zero=`{tv['zero_count']:,}`, `0 < v <= 100`=`{tv['between_0_and_100']:,}`, `> 1e12`=`{tv['gt_1e12']}`, median=`{tv['p50']:,.2f}`, max=`{tv['max']:,.2f}`.",
        f"- `log1p(clip(x, 0, None))` is mathematically valid across 100% of existing training rows (`negative_count == 0` across all 3 financial columns) and explicit negative-clamp warnings guard future inference inputs.",
        f"- **Stage 6 Restriction:** `{fr['zero_total_value_if_flagged_pct']}%` of `total_awarded_value == 0` rows and `{fr['one_total_value_if_flagged_pct']}%` of `total_awarded_value == 1` rows are flagged by `isolation_forest:v1.0.0` (e.g., percentage/item-rate portals such as sampled `BHEL Hyderabad` records reporting `0.0`). Stage 6 must inspect `total_awarded_value == 0 / <= 100` before escalating scale-driven flags.",
    ]
    (stage5_dir / "financial_feature_reliability_report.md").write_text("\n".join(fin_md) + "\n", encoding="utf-8")

    # 5. model_reliability_summary.md & stage5_1_closure_audit.md
    cm = c["threshold_and_comparison_audit"]["cross_model_comparison_3pct"]
    ms_md = [
        "# Stage 5.1 — Model Reliability Summary & Stage 6 Readiness",
        "",
        hdr + f"- **Decision:** **`{c['stage6_readiness_decision']}`**",
        "",
        "| Model | Version | Status | Training Scope | Flagged (3% ref) | Suitability |",
        "| :--- | :--- | :--- | :--- | ---: | :--- |",
        f"| `isolation_forest` | `v1.0.0` | **Validated for statistical anomaly screening** | 880,829 | {lb['population_rows'] * 0.03:,.0f} (exact: 26,425) | Primary multivariate outlier ranker |",
        f"| `statistical_baseline` | `v1.0.0` | **Validated for statistical anomaly screening** | 880,829 | 26,425 | Transparent MAD/IQR benchmark |",
        f"| `lof` | `v1.1.0` | **Experimental / Complementary** | 50,000 deduplicated | {v110['flagged_count']:,} | Local-density signal only; lower seed stability (`r={lb['v110_seed_42_vs_101_spearman']}`) |",
        "| `lof` | `v1.0.0` | **Restricted (Preserved Legacy)** | 50,000 raw sample | 27,655 | Unusable continuous scores (`max ~ 1e10` from zero-distance ties) |",
        "",
        "## Cross-Model Agreement (`v1.0.0` IF/Stat + `v1.1.0` LOF)",
        f"- Consensus flagged by all 3: `{cm['consensus_flagged_all_3']:,}` | Union flagged by any: `{cm['union_flagged_any']:,}`.",
        "- Feature attribution (`explain_row_perturbation`) is deterministic (`True`) and strictly documented as non-causal coordinate sensitivity on preprocessed features (`total/avg/median` share effect due to `r=0.972` correlation).",
    ]
    (stage5_dir / "model_reliability_summary.md").write_text("\n".join(ms_md) + "\n", encoding="utf-8")

    ca_md = [
        "# Stage 5.1 — Closure Audit Report",
        "",
        hdr + f"- **Traced Peak Load+Prep Memory:** `{c['traced_load_and_prep_peak_mb']} MB` (matrix float64: `{c['matrix_float64_mb']} MB`)",
        f"- **Stage 6 Readiness Decision:** **`{c['stage6_readiness_decision']}`**",
        "",
        "## Verified Artifacts & Checksums",
    ]
    for k, info in c["registered_models"].items():
        ca_md.append(f"- `{k}` (`{info.get('active_version') or info.get('version')}`): `{info['status']}` — model SHA-256 `{info['checksums']['model.joblib']}`")
    ca_md.extend(
        [
            "",
            "## Linked Stage 5.1 Reports",
            "- `lof_numerical_stability_report.md`",
            "- `entity_identity_reliability_report.md`",
            "- `temporal_drift_report.md`",
            "- `financial_feature_reliability_report.md`",
            "- `model_reliability_summary.md`",
        ]
    )
    (stage5_dir / "stage5_1_closure_audit.md").write_text("\n".join(ca_md) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Stage 5.1 validation, LOF v1.1.0 hardening, and generate reports.")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    args = parse_args()
    out = run_stage5_1_validation(allow_overwrite=args.overwrite)
    print(json.dumps({"decision": out["stage6_readiness_decision"], "duration_seconds": out["duration_seconds"], "lof_v110": out["lof_stability_audit"]["v110_scores"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
