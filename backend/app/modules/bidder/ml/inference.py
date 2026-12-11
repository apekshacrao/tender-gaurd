# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Phase 5.10 & 5.11: Reusable Stage 6 Python inference interface and batch Parquet scorer."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path
import time
from typing import Any, Mapping, Optional

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.ml.feature_audit import classify_entity_resolution
from app.modules.bidder.ml.preprocessing import BidderFeaturePreprocessor, load_bidder_feature_dataframe
from app.modules.bidder.ml.registry import ModelRegistry
from app.modules.bidder.ml.schemas import (
    BatchInferenceSummary,
    BidderAnomalyPrediction,
    ModelMetadata,
)

logger = logging.getLogger(__name__)

_LOADED_CACHE: dict[tuple[str, str, str], tuple[Any, BidderFeaturePreprocessor, ModelMetadata]] = {}


def clear_model_cache() -> None:
    """Clear in-process cached model artifacts (helpful for tests or registry reloads)."""
    _LOADED_CACHE.clear()


def list_available_models(registry: Optional[ModelRegistry] = None) -> dict[str, Any]:
    """List registered models and active versions."""
    reg = registry or ModelRegistry()
    return reg.list_models()


def get_model_metadata(
    model_name: str,
    version: Optional[str] = None,
    registry: Optional[ModelRegistry] = None,
) -> ModelMetadata:
    """Retrieve validated metadata for a registered model version."""
    reg = registry or ModelRegistry()
    return reg.get_metadata(model_name, version)


def load_model(
    model_name: str,
    version: Optional[str] = None,
    registry: Optional[ModelRegistry] = None,
) -> tuple[Any, BidderFeaturePreprocessor, ModelMetadata]:
    """Load and cache checksum-verified model + preprocessor artifacts."""
    reg = registry or ModelRegistry()
    resolved_ver = reg.resolve_version(model_name, version)
    cache_key = (str(reg.root.resolve()), model_name, resolved_ver)
    cached = _LOADED_CACHE.get(cache_key)
    if cached is not None:
        return cached
    loaded = reg.load_artifacts(model_name, resolved_ver)
    _LOADED_CACHE[cache_key] = loaded
    return loaded


def predict_bidder(
    bidder_features: Mapping[str, Any],
    model_name: str = "isolation_forest",
    version: Optional[str] = None,
    entity_resolution_status: str = "unresolved",
    bidder_id: Optional[str] = None,
    registry: Optional[ModelRegistry] = None,
) -> BidderAnomalyPrediction:
    """Score a single bidder feature dictionary using a registered Stage 5 model."""
    model_obj, prep, meta = load_model(model_name, version, registry=registry)
    X, missing_cnt, clean_inputs = prep.transform_single(bidder_features)
    score = float(model_obj.score_samples(X)[0])
    threshold = float(model_obj.threshold_)
    if not np.isfinite(score) or not np.isfinite(threshold):
        raise RuntimeError(f"Non-finite anomaly prediction encountered for model '{meta.model_name}:{meta.model_version}'.")
    is_anom = bool(score >= threshold)
    total_feats = len(prep.active_features_)
    completeness = round((total_feats - missing_cnt) / total_feats, 4) if total_feats else 1.0

    if hasattr(model_obj, "explain_row"):
        contribs = model_obj.explain_row(X[0], top_n=5)
    elif hasattr(model_obj, "explain_row_perturbation"):
        contribs = model_obj.explain_row_perturbation(X[0], top_n=5)
    else:
        contribs = []

    resolved_bid = str(bidder_id or bidder_features.get("bidder_entity_key") or "unknown")
    return BidderAnomalyPrediction(
        bidder_id=resolved_bid,
        entity_resolution_status=entity_resolution_status,
        model_name=meta.model_name,
        model_version=meta.model_version,
        feature_version=meta.feature_version,
        anomaly_score=round(score, 8),
        is_anomaly=is_anom,
        threshold=round(threshold, 8),
        scored_at=datetime.now(timezone.utc).isoformat(),
        input_feature_count=total_feats,
        missing_feature_count=missing_cnt,
        data_completeness=completeness,
        input_features=clean_inputs,
        feature_contributions=contribs,
        model_metadata={
            "model_status": meta.model_status,
            "preprocessing_version": meta.preprocessing_version,
            "score_convention": meta.score_convention,
            "hyperparameters": meta.hyperparameters,
        },
    )


def predict_batch(
    feature_dataset: pd.DataFrame | Path,
    model_name: str = "isolation_forest",
    version: Optional[str] = None,
    registry: Optional[ModelRegistry] = None,
    batch_size: int = 100_000,
) -> pd.DataFrame:
    """Score a full DataFrame or Parquet file in bounded batches preserving bidder IDs & versions."""
    model_obj, prep, meta = load_model(model_name, version, registry=registry)
    if isinstance(feature_dataset, Path):
        df = load_bidder_feature_dataframe(feature_dataset)
    else:
        df = feature_dataset

    if df.empty:
        return pd.DataFrame(
            columns=[
                "bidder_id",
                "entity_resolution_status",
                "model_name",
                "model_version",
                "feature_version",
                "anomaly_score",
                "is_anomaly",
                "threshold",
                "scored_at",
                "input_feature_count",
                "missing_feature_count",
                "data_completeness",
            ]
        )

    scored_ts = datetime.now(timezone.utc).isoformat()
    threshold = float(model_obj.threshold_)
    n_feats = len(prep.active_features_)
    out_frames: list[pd.DataFrame] = []

    for start in range(0, len(df), max(1, batch_size)):
        chunk = df.iloc[start : start + max(1, batch_size)]
        X_chunk, missing_cnt, _ = prep.transform_matrix(chunk)
        scores = model_obj.score_samples(X_chunk)
        if not np.all(np.isfinite(scores)):
            raise RuntimeError(f"Non-finite batch scores detected for '{meta.model_name}:{meta.model_version}'.")
        flags = scores >= threshold
        bidder_ids = (
            chunk["bidder_entity_key"].astype(str).tolist()
            if "bidder_entity_key" in chunk.columns
            else [str(i) for i in chunk.index.tolist()]
        )
        res_status = (
            classify_entity_resolution(chunk).tolist()
            if "bidder_entity_key" in chunk.columns
            else ["unresolved"] * len(chunk)
        )
        completeness = ((n_feats - missing_cnt) / n_feats).round(4) if n_feats else 1.0
        out_frames.append(
            pd.DataFrame(
                {
                    "bidder_id": bidder_ids,
                    "entity_resolution_status": res_status,
                    "model_name": meta.model_name,
                    "model_version": meta.model_version,
                    "feature_version": meta.feature_version,
                    "anomaly_score": scores.round(6),
                    "is_anomaly": flags.astype(bool),
                    "threshold": round(threshold, 6),
                    "scored_at": scored_ts,
                    "input_feature_count": n_feats,
                    "missing_feature_count": missing_cnt.astype(int),
                    "data_completeness": completeness,
                }
            )
        )

    return pd.concat(out_frames, ignore_index=True)


def run_batch_inference(
    *,
    feature_path: Path,
    predictions_dir: Path,
    registry: Optional[ModelRegistry] = None,
    model_versions: Optional[dict[str, str]] = None,
    batch_size: int = 100_000,
) -> dict[str, Any]:
    """Execute Stage 5.10 batch scoring across registered models and write separate Parquet outputs."""
    reg = registry or ModelRegistry()
    predictions_dir.mkdir(parents=True, exist_ok=True)
    df = load_bidder_feature_dataframe(feature_path)

    model_file_map = {
        "isolation_forest": "isolation_forest_scores.parquet",
        "lof": "lof_scores.parquet",
        "statistical_baseline": "statistical_anomaly_scores.parquet",
    }

    summaries: dict[str, Any] = {}
    comparison_df: Optional[pd.DataFrame] = None

    for model_name, filename in model_file_map.items():
        t0 = time.perf_counter()
        ver = (model_versions or {}).get(model_name)
        scored_df = predict_batch(df, model_name=model_name, version=ver, registry=reg, batch_size=batch_size)
        out_path = predictions_dir / filename
        tmp = out_path.with_suffix(".parquet.tmp")
        pq.write_table(pa.Table.from_pandas(scored_df, preserve_index=False), tmp, compression="snappy")
        tmp.replace(out_path)

        flagged_cnt = int(scored_df["is_anomaly"].sum()) if not scored_df.empty else 0
        total_cnt = int(len(scored_df))
        summaries[model_name] = BatchInferenceSummary(
            model_name=model_name,
            model_version=str(scored_df["model_version"].iloc[0]) if total_cnt else (ver or ""),
            feature_version=str(scored_df["feature_version"].iloc[0]) if total_cnt else "",
            total_scored=total_cnt,
            flagged_count=flagged_cnt,
            flagged_pct=round((flagged_cnt / total_cnt) * 100.0, 4) if total_cnt else 0.0,
            duration_seconds=round(time.perf_counter() - t0, 4),
            output_path=str(out_path),
        ).model_dump()

        if comparison_df is None:
            comparison_df = scored_df[["bidder_id", "entity_resolution_status", "feature_version"]].copy()
        comparison_df[f"{model_name}_score"] = scored_df["anomaly_score"]
        comparison_df[f"{model_name}_is_anomaly"] = scored_df["is_anomaly"]

    if comparison_df is not None:
        cmp_path = predictions_dir / "model_comparison.parquet"
        tmp = cmp_path.with_suffix(".parquet.tmp")
        pq.write_table(pa.Table.from_pandas(comparison_df, preserve_index=False), tmp, compression="snappy")
        tmp.replace(cmp_path)
        summaries["comparison_path"] = str(cmp_path)

    return summaries
