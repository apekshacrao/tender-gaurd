# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Phase 5.12: Reproducible end-to-end Stage 5 training, evaluation, registry, and batch inference CLI."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import platform
import time
from typing import Any, Optional
from uuid import uuid4

import sklearn

from app.modules.bidder.ml.evaluation import run_full_evaluation, summarize_score_distribution
from app.modules.bidder.ml.feature_audit import (
    EXCLUSION_REASONS,
    PRIMARY_MODEL_FEATURES,
    classify_entity_resolution,
    run_feature_audit,
)
from app.modules.bidder.ml.inference import clear_model_cache, run_batch_inference
from app.modules.bidder.ml.isolation_forest import IsolationForestConfig, IsolationForestDetector
from app.modules.bidder.ml.lof import LOFConfig, LOFNoveltyDetector, deduplicate_transformed_matrix
from app.modules.bidder.ml.preprocessing import (
    BidderFeaturePreprocessor,
    load_bidder_feature_dataframe,
    stratified_bidder_sample,
)
from app.modules.bidder.ml.registry import DEFAULT_REGISTRY_ROOT, ModelRegistry
from app.modules.bidder.ml.schemas import ModelMetadata
from app.modules.bidder.ml.statistical_detector import (
    StatisticalAnomalyDetector,
    StatisticalBaselineConfig,
)
from app.modules.bidder.pipeline.config import DATA_DIR, FEATURES_DATA_DIR

logger = logging.getLogger(__name__)


def run_stage5_training_pipeline(
    *,
    feature_path: Path = FEATURES_DATA_DIR / "tenders_aoc" / "v1" / "bidder_features.parquet",
    feature_version: str = "v1",
    model_version: str = "v1.0.0",
    stage5_dir: Path = DATA_DIR / "ml" / "stage5",
    registry_root: Path = DEFAULT_REGISTRY_ROOT,
    contamination: float = 0.03,
    random_state: int = 42,
    lof_train_sample_size: int = 50_000,
    eval_sample_size: int = 100_000,
    max_rows: Optional[int] = None,
    allow_overwrite: bool = False,
) -> dict[str, Any]:
    """Train, evaluate, register, and batch-score Isolation Forest, LOF, and Statistical baseline."""
    run_id = f"stage5_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:8]}"
    start_ts = datetime.now(timezone.utc).isoformat()
    t_pipeline = time.perf_counter()

    stage5_dir.mkdir(parents=True, exist_ok=True)
    runs_dir = stage5_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    predictions_dir = stage5_dir / "predictions"

    clear_model_cache()
    registry = ModelRegistry(registry_root)

    # 1. Feature audit (Phase 5.1 & 5.2)
    audit_report = run_feature_audit(
        feature_path=feature_path,
        output_md_path=stage5_dir / "feature_audit_report.md",
        output_json_path=stage5_dir / "feature_audit_report.json",
    )

    # 2. Load & preprocess full bidder feature population (Phase 5.3)
    df = load_bidder_feature_dataframe(feature_path, max_rows=max_rows)
    res_counts = {str(k): int(v) for k, v in classify_entity_resolution(df).value_counts().items()}

    prep = BidderFeaturePreprocessor(feature_names=PRIMARY_MODEL_FEATURES).fit(df)
    X_full, _, _ = prep.transform_matrix(df)
    excluded_features = [c for c in audit_report.get("excluded_features", [])]

    logger.info(
        "Loaded bidder_features rows=%d | active_features=%d | dropped_constant=%s",
        len(df),
        len(prep.active_features_),
        prep.dropped_constant_features_,
    )

    common_limitations = [
        "fireboy21/tenders_aoc lacks losing bidder identities/prices and verified collusion labels.",
        "low_bid_count_share and historical_award_rate are excluded from model inputs.",
        "Unsupervised anomaly_score measures statistical unusualness, NOT fraud or collusion probability.",
    ]

    # 3. Isolation Forest (Phase 5.4 — full dataset)
    if_cfg = IsolationForestConfig(
        n_estimators=200,
        max_samples=min(2048, len(X_full)),
        contamination=contamination,
        random_state=random_state,
    )
    if_det = IsolationForestDetector(feature_names=prep.active_features_, config=if_cfg).fit(X_full)
    t_inf = time.perf_counter()
    if_scores = if_det.score_samples(X_full)
    if_inf_sec = round(time.perf_counter() - t_inf, 4)
    if_dist = summarize_score_distribution(if_scores, if_scores >= if_det.threshold_)

    if_meta = registry.register_model(
        model_name="isolation_forest",
        model_version=model_version,
        model_obj=if_det,
        preprocessor_obj=prep,
        metadata=ModelMetadata(
            model_name="isolation_forest",
            model_version=model_version,
            feature_version=feature_version,
            preprocessing_version=prep.preprocessing_version,
            trained_at=datetime.now(timezone.utc).isoformat(),
            training_record_count=len(df),
            scoring_record_count=len(df),
            entity_resolution_coverage=res_counts,
            feature_list=list(prep.active_features_),
            excluded_features=excluded_features,
            hyperparameters=asdict(if_cfg),
            random_state=random_state,
            threshold=round(if_det.threshold_, 6),
            evaluation_metrics={"full_population_distribution": if_dist, "inference_seconds": if_inf_sec},
            python_version=platform.python_version(),
            sklearn_version=sklearn.__version__,
            limitations=common_limitations,
        ),
        allow_overwrite=allow_overwrite,
    )
    logger.info("Registered isolation_forest %s (train=%.2fs, infer=%.2fs)", model_version, if_det.train_duration_seconds_, if_inf_sec)

    # 4. LOF Novelty Detector (Phase 5.5 — deduplicated stratified subset, full-population batched inference)
    _, uniq_indices = deduplicate_transformed_matrix(X_full)
    df_lof_pool = df.iloc[uniq_indices].reset_index(drop=True)
    df_lof_train = stratified_bidder_sample(df_lof_pool, lof_train_sample_size, random_state=random_state)
    X_lof_train, _, _ = prep.transform_matrix(df_lof_train)
    lof_cfg = LOFConfig(
        n_neighbors=35,
        algorithm="kd_tree",
        metric="minkowski",
        p=2,
        contamination=contamination,
        max_train_samples=len(df_lof_train),
        deduplicate_reference=True,
        random_state=random_state,
    )
    lof_det = LOFNoveltyDetector(feature_names=prep.active_features_, config=lof_cfg).fit(X_lof_train)
    t_lof_inf = time.perf_counter()
    lof_scores = lof_det.score_samples(X_full)
    lof_inf_sec = round(time.perf_counter() - t_lof_inf, 4)
    lof_dist = summarize_score_distribution(lof_scores, lof_scores >= lof_det.threshold_)

    lof_meta = registry.register_model(
        model_name="lof",
        model_version=model_version,
        model_obj=lof_det,
        preprocessor_obj=prep,
        metadata=ModelMetadata(
            model_name="lof",
            model_version=model_version,
            feature_version=feature_version,
            preprocessing_version=prep.preprocessing_version,
            model_status="experimental_complementary_local_density",
            trained_at=datetime.now(timezone.utc).isoformat(),
            training_record_count=len(df_lof_train),
            scoring_record_count=len(df),
            entity_resolution_coverage=res_counts,
            feature_list=list(prep.active_features_),
            excluded_features=excluded_features,
            hyperparameters=asdict(lof_cfg),
            random_state=random_state,
            threshold=round(lof_det.threshold_, 6),
            evaluation_metrics={"full_population_distribution": lof_dist, "inference_seconds": lof_inf_sec},
            python_version=platform.python_version(),
            sklearn_version=sklearn.__version__,
            limitations=common_limitations + [
                f"Trained in novelty=True mode on a deduplicated stratified {len(df_lof_train):,}-bidder reference sample to prevent zero-distance density collapse.",
                "Experimental/complementary detector: moderate reference-sample seed stability compared to primary Isolation Forest.",
            ],
        ),
        allow_overwrite=allow_overwrite,
    )
    logger.info("Registered lof %s (train_rows=%d, train=%.2fs, infer=%.2fs)", model_version, len(df_lof_train), lof_det.train_duration_seconds_, lof_inf_sec)

    # 5. Statistical Baseline (Phase 5.6 — full dataset)
    st_cfg = StatisticalBaselineConfig(contamination=contamination)
    t_st = time.perf_counter()
    st_det = StatisticalAnomalyDetector(feature_names=prep.active_features_, config=st_cfg).fit(X_full)
    st_train_sec = round(time.perf_counter() - t_st, 4)
    t_st_inf = time.perf_counter()
    st_scores = st_det.score_samples(X_full)
    st_inf_sec = round(time.perf_counter() - t_st_inf, 4)
    st_dist = summarize_score_distribution(st_scores, st_scores >= st_det.threshold_)

    st_meta = registry.register_model(
        model_name="statistical_baseline",
        model_version=model_version,
        model_obj=st_det,
        preprocessor_obj=prep,
        metadata=ModelMetadata(
            model_name="statistical_baseline",
            model_version=model_version,
            feature_version=feature_version,
            preprocessing_version=prep.preprocessing_version,
            trained_at=datetime.now(timezone.utc).isoformat(),
            training_record_count=len(df),
            scoring_record_count=len(df),
            entity_resolution_coverage=res_counts,
            feature_list=list(prep.active_features_),
            excluded_features=excluded_features,
            hyperparameters=asdict(st_cfg),
            random_state=random_state,
            threshold=round(st_det.threshold_, 6),
            evaluation_metrics={"full_population_distribution": st_dist, "train_seconds": st_train_sec, "inference_seconds": st_inf_sec},
            python_version=platform.python_version(),
            sklearn_version=sklearn.__version__,
            limitations=common_limitations,
        ),
        allow_overwrite=allow_overwrite,
    )
    logger.info("Registered statistical_baseline %s (train=%.2fs, infer=%.2fs)", model_version, st_train_sec, st_inf_sec)

    # 6. Full unsupervised evaluation (Phase 5.7)
    eval_json = stage5_dir / "model_evaluation_report.json"
    eval_md = stage5_dir / "model_evaluation_report.md"
    eval_report = run_full_evaluation(
        df=df,
        preprocessor=prep,
        X_full=X_full,
        if_detector=if_det,
        if_scores=if_scores,
        lof_detector=lof_det,
        lof_scores=lof_scores,
        stat_detector=st_det,
        stat_scores=st_scores,
        output_json_path=eval_json,
        output_md_path=eval_md,
        eval_sample_size=eval_sample_size,
        random_state=random_state,
    )

    # 7. Batch inference writing Parquet outputs (Phase 5.10)
    batch_summary = run_batch_inference(
        feature_path=feature_path,
        predictions_dir=predictions_dir,
        registry=registry,
        model_versions={
            "isolation_forest": if_meta.model_version,
            "lof": lof_meta.model_version,
            "statistical_baseline": st_meta.model_version,
        },
    )

    run_record = {
        "run_id": run_id,
        "start_time": start_ts,
        "end_time": datetime.now(timezone.utc).isoformat(),
        "total_duration_seconds": round(time.perf_counter() - t_pipeline, 4),
        "feature_version": feature_version,
        "dataset_rows": len(df),
        "selected_features": list(prep.active_features_),
        "excluded_features": {k: EXCLUSION_REASONS.get(k, "excluded") for k in excluded_features},
        "random_seed": random_state,
        "models": {
            "isolation_forest": {"version": if_meta.model_version, "train_seconds": if_det.train_duration_seconds_, "inference_seconds": if_inf_sec, "artifact_dir": str(registry.root / "isolation_forest" / if_meta.model_version)},
            "lof": {"version": lof_meta.model_version, "train_rows": len(df_lof_train), "train_seconds": lof_det.train_duration_seconds_, "inference_seconds": lof_inf_sec, "artifact_dir": str(registry.root / "lof" / lof_meta.model_version)},
            "statistical_baseline": {"version": st_meta.model_version, "train_seconds": st_train_sec, "inference_seconds": st_inf_sec, "artifact_dir": str(registry.root / "statistical_baseline" / st_meta.model_version)},
        },
        "evaluation_report_json": str(eval_json),
        "evaluation_report_md": str(eval_md),
        "batch_inference": batch_summary,
        "warnings": [],
        "errors": [],
    }
    (runs_dir / f"{run_id}.json").write_text(json.dumps(run_record, indent=2), encoding="utf-8")
    return {
        "run_record": run_record,
        "evaluation_summary": eval_report["score_distributions"],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train, evaluate, register, and batch-score Stage 5 bidder ML models.")
    parser.add_argument("--version", default="v1.0.0", help="Model version string")
    parser.add_argument("--feature-version", default="v1")
    parser.add_argument("--contamination", type=float, default=0.03)
    parser.add_argument("--lof-sample-size", type=int, default=50_000)
    parser.add_argument("--eval-sample-size", type=int, default=100_000)
    parser.add_argument("--max-rows", type=int, default=None)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    args = parse_args()
    feat_path = FEATURES_DATA_DIR / "tenders_aoc" / args.feature_version / "bidder_features.parquet"
    res = run_stage5_training_pipeline(
        feature_path=feat_path,
        feature_version=args.feature_version,
        model_version=args.version,
        contamination=args.contamination,
        lof_train_sample_size=args.lof_sample_size,
        eval_sample_size=args.eval_sample_size,
        max_rows=args.max_rows,
        allow_overwrite=args.overwrite,
    )
    print(json.dumps(res["run_record"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
