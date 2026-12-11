# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Phase 5.7: Unsupervised evaluation framework (distribution, stability, ablation, temporal, synthetic)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from app.modules.bidder.ml.feature_audit import (
    FEATURE_GROUPS,
    HEAVY_TAILED_LOG_FEATURES,
    PRIMARY_MODEL_FEATURES,
)
from app.modules.bidder.ml.isolation_forest import IsolationForestConfig, IsolationForestDetector
from app.modules.bidder.ml.lof import LOFConfig, LOFNoveltyDetector
from app.modules.bidder.ml.preprocessing import BidderFeaturePreprocessor, stratified_bidder_sample
from app.modules.bidder.ml.statistical_detector import (
    StatisticalAnomalyDetector,
    StatisticalBaselineConfig,
)


def summarize_score_distribution(scores: np.ndarray, flags: np.ndarray) -> dict[str, Any]:
    """Compute unsupervised score distribution metrics without assuming ground-truth fraud labels."""
    if len(scores) == 0:
        return {"count": 0, "flagged_count": 0, "flagged_pct": 0.0}
    flagged = int(np.sum(flags))
    return {
        "count": int(len(scores)),
        "min": round(float(np.min(scores)), 6),
        "max": round(float(np.max(scores)), 6),
        "mean": round(float(np.mean(scores)), 6),
        "median": round(float(np.median(scores)), 6),
        "std": round(float(np.std(scores)), 6),
        "p50": round(float(np.percentile(scores, 50)), 6),
        "p90": round(float(np.percentile(scores, 90)), 6),
        "p95": round(float(np.percentile(scores, 95)), 6),
        "p99": round(float(np.percentile(scores, 99)), 6),
        "flagged_count": flagged,
        "flagged_pct": round((flagged / len(scores)) * 100.0, 4),
    }


def _jaccard_overlap(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    inter = int(np.sum(mask_a & mask_b))
    union = int(np.sum(mask_a | mask_b))
    return round(inter / union, 4) if union > 0 else 1.0


def _top_k_overlap(scores_a: np.ndarray, scores_b: np.ndarray, k: int) -> float:
    k_eff = min(k, len(scores_a), len(scores_b))
    if k_eff <= 0:
        return 0.0
    top_a = set(np.argsort(scores_a)[-k_eff:].tolist())
    top_b = set(np.argsort(scores_b)[-k_eff:].tolist())
    return round(len(top_a & top_b) / k_eff, 4)


def _spearman_safe(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return 0.0
    corr, _ = spearmanr(a, b)
    return 0.0 if np.isnan(corr) else round(float(corr), 4)


def evaluate_contamination_sensitivity(
    X_eval: np.ndarray,
    feature_names: list[str],
    contaminations: tuple[float, ...] = (0.01, 0.03, 0.05),
    random_state: int = 42,
) -> dict[str, Any]:
    """Compare flagged populations across contamination settings."""
    iforest_runs: dict[str, dict[str, Any]] = {}
    stat_runs: dict[str, dict[str, Any]] = {}
    for c in contaminations:
        if_det = IsolationForestDetector(
            feature_names=feature_names,
            config=IsolationForestConfig(n_estimators=150, max_samples=min(2048, len(X_eval)), contamination=c, random_state=random_state),
        ).fit(X_eval)
        if_scores = if_det.score_samples(X_eval)
        if_flags = if_scores >= if_det.threshold_
        iforest_runs[str(c)] = {
            "threshold": round(if_det.threshold_, 6),
            "distribution": summarize_score_distribution(if_scores, if_flags),
        }

        st_det = StatisticalAnomalyDetector(
            feature_names=feature_names,
            config=StatisticalBaselineConfig(contamination=c),
        ).fit(X_eval)
        st_scores = st_det.score_samples(X_eval)
        st_flags = st_scores >= st_det.threshold_
        stat_runs[str(c)] = {
            "threshold": round(st_det.threshold_, 6),
            "distribution": summarize_score_distribution(st_scores, st_flags),
        }
    return {"eval_rows": int(len(X_eval)), "isolation_forest": iforest_runs, "statistical_baseline": stat_runs}


def evaluate_seed_stability(
    X_eval: np.ndarray,
    feature_names: list[str],
    seeds: tuple[int, ...] = (42, 101, 202),
    contamination: float = 0.03,
) -> dict[str, Any]:
    """Measure rank correlation and flagged overlap across Isolation Forest random seeds."""
    base_seed = seeds[0]
    runs: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for s in seeds:
        det = IsolationForestDetector(
            feature_names=feature_names,
            config=IsolationForestConfig(n_estimators=150, max_samples=min(2048, len(X_eval)), contamination=contamination, random_state=s),
        ).fit(X_eval)
        sc = det.score_samples(X_eval)
        fl = sc >= det.threshold_
        runs[s] = (sc, fl)

    base_sc, base_fl = runs[base_seed]
    top_k = min(1000, max(1, len(X_eval) // 20))
    comparisons = []
    for s in seeds[1:]:
        sc, fl = runs[s]
        comparisons.append(
            {
                "seed_a": base_seed,
                "seed_b": s,
                "spearman_r": _spearman_safe(base_sc, sc),
                "flagged_jaccard": _jaccard_overlap(base_fl, fl),
                f"top_{top_k}_overlap": _top_k_overlap(base_sc, sc, top_k),
            }
        )
    return {"eval_rows": int(len(X_eval)), "seeds": list(seeds), "comparisons": comparisons}


def evaluate_feature_ablation(
    df_eval: pd.DataFrame,
    contamination: float = 0.03,
    random_state: int = 42,
) -> dict[str, Any]:
    """Remove feature families individually and inspect rank shift vs full primary feature set."""
    base_prep = BidderFeaturePreprocessor(feature_names=PRIMARY_MODEL_FEATURES).fit(df_eval)
    X_base, _, _ = base_prep.transform_matrix(df_eval)
    base_det = IsolationForestDetector(
        feature_names=base_prep.active_features_,
        config=IsolationForestConfig(n_estimators=150, max_samples=min(2048, len(X_base)), contamination=contamination, random_state=random_state),
    ).fit(X_base)
    base_sc = base_det.score_samples(X_base)
    base_fl = base_sc >= base_det.threshold_
    top_k = min(1000, max(1, len(X_base) // 20))

    ablation_results: dict[str, Any] = {}
    for group_name, drop_cols in FEATURE_GROUPS.items():
        kept = tuple(c for c in PRIMARY_MODEL_FEATURES if c not in drop_cols)
        if not kept:
            continue
        prep = BidderFeaturePreprocessor(
            feature_names=kept,
            log_features=tuple(c for c in HEAVY_TAILED_LOG_FEATURES if c in kept),
        ).fit(df_eval)
        X_sub, _, _ = prep.transform_matrix(df_eval)
        det = IsolationForestDetector(
            feature_names=prep.active_features_,
            config=IsolationForestConfig(n_estimators=150, max_samples=min(2048, len(X_sub)), contamination=contamination, random_state=random_state),
        ).fit(X_sub)
        sc = det.score_samples(X_sub)
        fl = sc >= det.threshold_
        ablation_results[f"without_{group_name}"] = {
            "dropped_features": list(drop_cols),
            "remaining_feature_count": len(prep.active_features_),
            "spearman_r_vs_full": _spearman_safe(base_sc, sc),
            "flagged_jaccard_vs_full": _jaccard_overlap(base_fl, fl),
            f"top_{top_k}_overlap": _top_k_overlap(base_sc, sc, top_k),
        }
    return {"eval_rows": int(len(df_eval)), "groups": ablation_results}


def run_synthetic_anomaly_checks(
    preprocessor: BidderFeaturePreprocessor,
    if_detector: IsolationForestDetector,
    lof_detector: LOFNoveltyDetector,
    stat_detector: StatisticalAnomalyDetector,
) -> dict[str, Any]:
    """Validate model directional response on controlled synthetic feature profiles.

    Note: Synthetic checks verify mathematical sensitivity only; they do NOT measure real-world fraud accuracy.
    """
    med = preprocessor.medians_
    baseline_profile = {col: med.get(col, 1.0) for col in preprocessor.active_features_}

    scenarios: dict[str, dict[str, float]] = {
        "typical_median_peer": dict(baseline_profile),
        "extreme_contract_value_spike": {
            **baseline_profile,
            "total_awarded_value": max(med.get("total_awarded_value", 1e6) * 1000.0, 1e10),
            "avg_contract_value": max(med.get("avg_contract_value", 1e6) * 500.0, 5e9),
            "median_contract_value": max(med.get("median_contract_value", 1e6) * 500.0, 5e9),
        },
        "extreme_single_org_streak": {
            **baseline_profile,
            "awards_received_count": 250.0,
            "observed_tenders_count": 200.0,
            "unique_organisations_count": 1.0,
            "max_org_award_count": 250.0,
            "top_org_award_share": 1.0,
            "max_consecutive_org_wins": 120.0,
        },
        "high_graph_connectivity_and_rotation": {
            **baseline_profile,
            "org_rotation_partner_count": 500.0,
            "graph_degree": 400.0,
            "graph_weighted_degree": 1200.0,
            "unique_organisations_count": 40.0,
        },
        "multi_feature_combined_outlier": {
            **baseline_profile,
            "awards_received_count": 500.0,
            "observed_tenders_count": 400.0,
            "total_awarded_value": 1e11,
            "avg_contract_value": 2e8,
            "max_org_award_count": 450.0,
            "max_consecutive_org_wins": 80.0,
            "org_rotation_partner_count": 600.0,
            "graph_degree": 350.0,
            "graph_weighted_degree": 1500.0,
        },
    }

    rows_df = pd.DataFrame(list(scenarios.values()))
    X_syn, _, _ = preprocessor.transform_matrix(rows_df)
    if_sc = if_detector.score_samples(X_syn)
    lof_sc = lof_detector.score_samples(X_syn)
    st_sc = stat_detector.score_samples(X_syn)

    results: dict[str, Any] = {}
    for idx, name in enumerate(scenarios.keys()):
        results[name] = {
            "isolation_forest": {"score": round(float(if_sc[idx]), 6), "is_anomaly": bool(if_sc[idx] >= if_detector.threshold_)},
            "lof": {"score": round(float(lof_sc[idx]), 6), "is_anomaly": bool(lof_sc[idx] >= lof_detector.threshold_)},
            "statistical_baseline": {"score": round(float(st_sc[idx]), 6), "is_anomaly": bool(st_sc[idx] >= stat_detector.threshold_)},
        }

    base_if = results["typical_median_peer"]["isolation_forest"]["score"]
    base_lof = results["typical_median_peer"]["lof"]["score"]
    base_st = results["typical_median_peer"]["statistical_baseline"]["score"]
    directional_checks = {
        "iforest_multi_outlier_higher_than_median": results["multi_feature_combined_outlier"]["isolation_forest"]["score"] > base_if,
        "lof_multi_outlier_higher_than_median": results["multi_feature_combined_outlier"]["lof"]["score"] > base_lof,
        "stat_multi_outlier_higher_than_median": results["multi_feature_combined_outlier"]["statistical_baseline"]["score"] > base_st,
    }
    return {
        "scenarios": results,
        "directional_checks": directional_checks,
        "note": "Synthetic checks validate software/algorithm sensitivity ONLY, not real-world collusion accuracy.",
    }


def evaluate_temporal_validation(
    df: pd.DataFrame,
    cutoff_iso: str = "2024-06-30T23:59:59+00:00",
    contamination: float = 0.03,
    random_state: int = 42,
) -> dict[str, Any]:
    """Retrospective temporal distribution analysis: fit pre-cutoff cohort and score post-cutoff cohort.

    Important: Because `bidder_features` aggregates cumulative bidder activity up to `last_award_date_iso`,
    this evaluates retrospective distribution shift across activity cohorts rather than future-fraud prediction.
    Preprocessing (medians/log/RobustScaler) is fitted strictly on the pre-cutoff training split.
    """
    if "last_award_date_iso" not in df.columns:
        return {"available": False, "reason": "last_award_date_iso column missing"}

    dt = pd.to_datetime(df["last_award_date_iso"], errors="coerce", utc=True)
    # Exclude implausible portal date typos (e.g., 0002-12-02 or 9999-01-01) and inverted windows
    plausible = dt.notna() & (dt >= pd.Timestamp("2005-01-01T00:00:00+00:00")) & (dt <= pd.Timestamp("2026-12-31T23:59:59+00:00"))
    if "first_award_date_iso" in df.columns:
        dt_first = pd.to_datetime(df["first_award_date_iso"], errors="coerce", utc=True)
        inverted = dt_first.notna() & dt.notna() & (dt_first > dt)
        plausible = plausible & (~inverted)
    cutoff_ts = pd.Timestamp(cutoff_iso)
    train_mask = plausible & (dt <= cutoff_ts)
    val_mask = plausible & (dt > cutoff_ts)

    n_train = int(train_mask.sum())
    n_val = int(val_mask.sum())
    if n_train < 50 or n_val < 20:
        return {"available": False, "reason": "insufficient_temporal_partition_rows", "train_rows": n_train, "val_rows": n_val}

    df_train = df.loc[train_mask]
    df_val = df.loc[val_mask]
    if len(df_train) > 100_000:
        df_train = stratified_bidder_sample(df_train, 100_000, random_state=random_state)
    if len(df_val) > 100_000:
        df_val = stratified_bidder_sample(df_val, 100_000, random_state=random_state)

    prep = BidderFeaturePreprocessor(feature_names=PRIMARY_MODEL_FEATURES).fit(df_train)
    X_tr, _, _ = prep.transform_matrix(df_train)
    X_va, _, _ = prep.transform_matrix(df_val)

    det = IsolationForestDetector(
        feature_names=prep.active_features_,
        config=IsolationForestConfig(n_estimators=150, max_samples=min(2048, len(X_tr)), contamination=contamination, random_state=random_state),
    ).fit(X_tr)
    sc_tr = det.score_samples(X_tr)
    sc_va = det.score_samples(X_va)

    return {
        "available": True,
        "analysis_type": "retrospective_temporal_distribution_analysis",
        "cutoff_date": cutoff_iso,
        "plausible_date_rows": int(plausible.sum()),
        "excluded_implausible_date_rows": int((~plausible).sum()),
        "train_rows_sampled": int(len(df_train)),
        "val_rows_sampled": int(len(df_val)),
        "train_distribution": summarize_score_distribution(sc_tr, sc_tr >= det.threshold_),
        "validation_distribution": summarize_score_distribution(sc_va, sc_va >= det.threshold_),
    }


def compare_models(
    if_scores: np.ndarray,
    if_flags: np.ndarray,
    lof_scores: np.ndarray,
    lof_flags: np.ndarray,
    stat_scores: np.ndarray,
    stat_flags: np.ndarray,
) -> dict[str, Any]:
    """Compare anomaly rankings and flagged sets across the three complementary detectors."""
    top_k = min(1000, max(1, len(if_scores) // 20))
    pairs = [
        ("isolation_forest", "lof", if_scores, if_flags, lof_scores, lof_flags),
        ("isolation_forest", "statistical_baseline", if_scores, if_flags, stat_scores, stat_flags),
        ("lof", "statistical_baseline", lof_scores, lof_flags, stat_scores, stat_flags),
    ]
    pairwise = []
    for na, nb, sa, fa, sb, fb in pairs:
        pairwise.append(
            {
                "model_a": na,
                "model_b": nb,
                "spearman_r": _spearman_safe(sa, sb),
                "flagged_jaccard": _jaccard_overlap(fa, fb),
                f"top_{top_k}_overlap": _top_k_overlap(sa, sb, top_k),
            }
        )

    flagged_by_all_3 = int(np.sum(if_flags & lof_flags & stat_flags))
    flagged_by_any = int(np.sum(if_flags | lof_flags | stat_flags))
    return {
        "scored_rows": int(len(if_scores)),
        "pairwise": pairwise,
        "consensus_flagged_all_3": flagged_by_all_3,
        "union_flagged_any": flagged_by_any,
    }


def run_full_evaluation(
    *,
    df: pd.DataFrame,
    preprocessor: BidderFeaturePreprocessor,
    X_full: np.ndarray,
    if_detector: IsolationForestDetector,
    if_scores: np.ndarray,
    lof_detector: LOFNoveltyDetector,
    lof_scores: np.ndarray,
    stat_detector: StatisticalAnomalyDetector,
    stat_scores: np.ndarray,
    output_json_path: Path,
    output_md_path: Path,
    eval_sample_size: int = 100_000,
    random_state: int = 42,
) -> dict[str, Any]:
    """Run complete label-free evaluation suite and persist JSON & Markdown reports."""
    if_flags = if_scores >= if_detector.threshold_
    lof_flags = lof_scores >= lof_detector.threshold_
    stat_flags = stat_scores >= stat_detector.threshold_

    df_eval = stratified_bidder_sample(df, eval_sample_size, random_state=random_state) if len(df) > eval_sample_size else df
    X_eval, _, _ = preprocessor.transform_matrix(df_eval)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_population_rows": int(len(df)),
        "experiment_sample_rows": int(len(df_eval)),
        "score_distributions": {
            "isolation_forest": summarize_score_distribution(if_scores, if_flags),
            "lof": summarize_score_distribution(lof_scores, lof_flags),
            "statistical_baseline": summarize_score_distribution(stat_scores, stat_flags),
        },
        "contamination_sensitivity": evaluate_contamination_sensitivity(
            X_eval, preprocessor.active_features_, random_state=random_state
        ),
        "seed_stability": evaluate_seed_stability(
            X_eval, preprocessor.active_features_, seeds=(42, 101, 202)
        ),
        "feature_ablation": evaluate_feature_ablation(df_eval, random_state=random_state),
        "synthetic_anomaly_checks": run_synthetic_anomaly_checks(
            preprocessor, if_detector, lof_detector, stat_detector
        ),
        "temporal_validation": evaluate_temporal_validation(df, random_state=random_state),
        "cross_model_comparison": compare_models(
            if_scores, if_flags, lof_scores, lof_flags, stat_scores, stat_flags
        ),
        "evaluation_limitations": [
            "No verified fraud or collusion ground-truth labels exist in fireboy21/tenders_aoc; accuracy, precision, recall, F1, and ROC-AUC for real collusion are intentionally omitted.",
            "LOF is fitted in novelty=True mode on a deduplicated stratified 50,000-bidder reference sample and scored over all records in batches to maintain finite scores and bounded memory.",
            "Temporal splits exclude implausible portal timestamps outside 2005–2026 (e.g., 0002 / 9999) and reflect retrospective cumulative-tenure cohort drift rather than future misconduct prediction.",
        ],
    }

    output_json_path.parent.mkdir(parents=True, exist_ok=True)
    output_json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    output_md_path.write_text(_render_eval_markdown(report), encoding="utf-8")
    return report


def _render_eval_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# TenderGuard Stage 5 — Unsupervised Model Evaluation Report",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Full Scoring Population: **{report['total_population_rows']:,}** | Sensitivity/Ablation Sample: **{report['experiment_sample_rows']:,}**",
        "",
        "## 1. Score Distributions (Higher = More Unusual)",
        "| Model | Count | Min | Median | Mean | P95 | P99 | Max | Flagged | Flagged % |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mname, d in report["score_distributions"].items():
        lines.append(
            f"| `{mname}` | {d['count']:,} | {d['min']} | {d['median']} | {d['mean']} | "
            f"{d['p95']} | {d['p99']} | {d['max']} | {d['flagged_count']:,} | {d['flagged_pct']:.2f}% |"
        )

    lines.extend(["", "## 2. Cross-Model Comparison (Full Population)"])
    cmp_data = report["cross_model_comparison"]
    lines.append(
        f"- Consensus flagged by all 3 models: **{cmp_data['consensus_flagged_all_3']:,}** | "
        f"Flagged by any model: **{cmp_data['union_flagged_any']:,}**"
    )
    for p in cmp_data["pairwise"]:
        lines.append(
            f"- `{p['model_a']}` vs `{p['model_b']}`: Spearman `r = {p['spearman_r']}`, "
            f"Flagged Jaccard = `{p['flagged_jaccard']}`"
        )

    lines.extend(["", "## 3. Isolation Forest Seed Stability"])
    for c in report["seed_stability"]["comparisons"]:
        lines.append(
            f"- Seed `{c['seed_a']}` vs `{c['seed_b']}`: Spearman `r = {c['spearman_r']}`, "
            f"Flagged Jaccard = `{c['flagged_jaccard']}`"
        )

    lines.extend(["", "## 4. Feature Group Ablation"])
    for grp, info in report["feature_ablation"]["groups"].items():
        lines.append(
            f"- `{grp}` (remaining={info['remaining_feature_count']}): "
            f"Spearman `r = {info['spearman_r_vs_full']}`, Flagged Jaccard = `{info['flagged_jaccard_vs_full']}`"
        )

    lines.extend(["", "## 5. Synthetic Directional Checks (Software Mechanics Only)"])
    lines.append(f"- Checks: `{report['synthetic_anomaly_checks']['directional_checks']}`")

    lines.extend(["", "## 6. Temporal Validation"])
    tv = report["temporal_validation"]
    if tv.get("available"):
        lines.append(
            f"- Cutoff `{tv['cutoff_date']}` (excluded implausible dates: {tv['excluded_implausible_date_rows']:,}): "
            f"train={tv['train_rows_sampled']:,} (flagged={tv['train_distribution']['flagged_pct']:.2f}%), "
            f"val={tv['val_rows_sampled']:,} (flagged={tv['validation_distribution']['flagged_pct']:.2f}%)"
        )
    else:
        lines.append(f"- Unavailable: `{tv}`")

    lines.extend(["", "## 7. Limitations"])
    for lim in report["evaluation_limitations"]:
        lines.append(f"- {lim}")
    return "\n".join(lines) + "\n"
