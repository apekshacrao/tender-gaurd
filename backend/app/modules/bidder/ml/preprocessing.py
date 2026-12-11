# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Phase 5.3: Deterministic preprocessing and dataset loading for Stage 5 anomaly models."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import RobustScaler

from app.modules.bidder.ml.feature_audit import (
    HEAVY_TAILED_LOG_FEATURES,
    PRIMARY_MODEL_FEATURES,
    classify_entity_resolution,
)

logger = logging.getLogger(__name__)

PREPROCESSING_VERSION = "stage5_prep_v1"

DATASET_READ_COLUMNS: tuple[str, ...] = (
    "bidder_entity_key",
    "matched_cin",
    "bidder_display_name",
    "first_award_date_iso",
    "last_award_date_iso",
) + PRIMARY_MODEL_FEATURES


@dataclass
class PreparedBidderDataset:
    """Container separating model matrix `X` from bidder identifiers and completeness metadata."""

    X: np.ndarray
    feature_names: list[str]
    bidder_ids: list[str]
    entity_resolution_status: list[str]
    missing_feature_counts: np.ndarray
    raw_features_df: pd.DataFrame
    metadata_df: pd.DataFrame


def load_bidder_feature_dataframe(
    feature_path: Path,
    columns: Optional[Sequence[str]] = None,
    max_rows: Optional[int] = None,
) -> pd.DataFrame:
    """Load Stage 3 `bidder_features.parquet` using PyArrow column projection."""
    pf = pq.ParquetFile(feature_path)
    avail = set(pf.schema_arrow.names)
    req_cols = list(columns or DATASET_READ_COLUMNS)
    selected = [c for c in req_cols if c in avail]
    table = pq.read_table(feature_path, columns=selected)
    df = table.to_pandas()
    if max_rows is not None and len(df) > max_rows:
        df = df.head(max_rows).copy()
    return df


@dataclass
class BidderFeaturePreprocessor:
    """Reproducible median-imputation + log1p (skewed) + RobustScaler preprocessor."""

    feature_names: tuple[str, ...] = PRIMARY_MODEL_FEATURES
    log_features: tuple[str, ...] = HEAVY_TAILED_LOG_FEATURES
    preprocessing_version: str = PREPROCESSING_VERSION
    drop_constant_features: bool = True

    active_features_: list[str] = field(default_factory=list, init=False)
    dropped_constant_features_: list[str] = field(default_factory=list, init=False)
    log_indices_: list[int] = field(default_factory=list, init=False)
    imputer_: SimpleImputer = field(default_factory=lambda: SimpleImputer(strategy="median"), init=False)
    scaler_: RobustScaler = field(default_factory=RobustScaler, init=False)
    medians_: dict[str, float] = field(default_factory=dict, init=False)
    is_fitted_: bool = field(default=False, init=False)

    def _extract_numeric_matrix(
        self, df: pd.DataFrame, features: Sequence[str]
    ) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
        """Extract numeric float64 array, replace +/-inf with NaN, and count per-row missingness."""
        ordered = pd.DataFrame(index=df.index)
        for col in features:
            if col in df.columns:
                s = pd.to_numeric(df[col], errors="coerce").astype("float64")
            else:
                s = pd.Series(np.nan, index=df.index, dtype="float64")
            ordered[col] = s.replace([np.inf, -np.inf], np.nan)

        raw_arr = ordered.to_numpy(dtype=np.float64, copy=True)
        missing_counts = np.isnan(raw_arr).sum(axis=1).astype(np.int32)
        return raw_arr, missing_counts, ordered

    def fit(self, df: pd.DataFrame) -> "BidderFeaturePreprocessor":
        """Fit median imputer, constant-column filter, and RobustScaler on training features."""
        raw_arr, _, ordered = self._extract_numeric_matrix(df, self.feature_names)

        active: list[str] = []
        dropped: list[str] = []
        for idx, col in enumerate(self.feature_names):
            col_vals = raw_arr[:, idx]
            valid = col_vals[~np.isnan(col_vals)]
            if self.drop_constant_features and (len(valid) == 0 or np.nanmin(valid) == np.nanmax(valid)):
                dropped.append(col)
            else:
                active.append(col)

        if not active:
            raise ValueError("No non-constant features available to fit preprocessor.")

        self.active_features_ = active
        self.dropped_constant_features_ = dropped
        self.log_indices_ = [i for i, col in enumerate(active) if col in self.log_features]

        active_arr = ordered[active].to_numpy(dtype=np.float64, copy=True)
        imputed = self.imputer_.fit_transform(active_arr)
        self.medians_ = {col: float(val) for col, val in zip(active, self.imputer_.statistics_)}

        if self.log_indices_:
            for idx in self.log_indices_:
                col_name = active[idx]
                neg_mask = imputed[:, idx] < 0.0
                if np.any(neg_mask):
                    logger.warning(
                        "Clamped %d negative value(s) in log1p feature '%s' before log transformation.",
                        int(neg_mask.sum()),
                        col_name,
                    )
                imputed[:, idx] = np.log1p(np.maximum(imputed[:, idx], 0.0))

        self.scaler_.fit(imputed)
        self.is_fitted_ = True
        return self

    def transform_matrix(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
        """Apply fitted transformations identically for validation or inference."""
        if not self.is_fitted_:
            raise RuntimeError("BidderFeaturePreprocessor must be fitted before calling transform.")

        raw_arr, missing_counts, ordered = self._extract_numeric_matrix(df, self.active_features_)
        imputed = self.imputer_.transform(raw_arr)
        if self.log_indices_:
            for idx in self.log_indices_:
                neg_mask = imputed[:, idx] < 0.0
                if np.any(neg_mask):
                    logger.warning(
                        "Clamped %d negative value(s) in log1p feature '%s' during transform.",
                        int(neg_mask.sum()),
                        self.active_features_[idx],
                    )
                imputed[:, idx] = np.log1p(np.maximum(imputed[:, idx], 0.0))
        scaled = self.scaler_.transform(imputed)
        # Guard against zero-IQR features producing inf/nan if unseen edge inputs occur
        scaled = np.nan_to_num(scaled, nan=0.0, posinf=0.0, neginf=0.0)
        return scaled, missing_counts, ordered

    def transform_single(self, features: Mapping[str, Any]) -> tuple[np.ndarray, int, dict[str, Optional[float]]]:
        """Transform a single bidder feature dictionary without altering feature order."""
        row_df = pd.DataFrame([{col: features.get(col) for col in self.active_features_}])
        X, missing_counts, ordered = self.transform_matrix(row_df)
        clean_inputs: dict[str, Optional[float]] = {}
        for col in self.active_features_:
            val = ordered[col].iloc[0]
            clean_inputs[col] = None if pd.isna(val) else float(val)
        return X, int(missing_counts[0]), clean_inputs

    def prepare_dataset(self, df: pd.DataFrame) -> PreparedBidderDataset:
        """Return separated transformed matrix `X`, bidder IDs, and resolution status."""
        X, missing_counts, raw_df = self.transform_matrix(df)
        bidder_ids = (
            df["bidder_entity_key"].astype(str).tolist()
            if "bidder_entity_key" in df.columns
            else [str(i) for i in range(len(df))]
        )
        if "bidder_entity_key" in df.columns:
            res_status = classify_entity_resolution(df).tolist()
        else:
            res_status = ["unresolved"] * len(df)

        meta_cols = [c for c in ("bidder_entity_key", "matched_cin", "bidder_display_name", "first_award_date_iso", "last_award_date_iso") if c in df.columns]
        meta_df = df[meta_cols].copy() if meta_cols else pd.DataFrame(index=df.index)
        return PreparedBidderDataset(
            X=X,
            feature_names=list(self.active_features_),
            bidder_ids=bidder_ids,
            entity_resolution_status=res_status,
            missing_feature_counts=missing_counts,
            raw_features_df=raw_df,
            metadata_df=meta_df,
        )


def stratified_bidder_sample(
    df: pd.DataFrame,
    n_samples: int,
    random_state: int = 42,
) -> pd.DataFrame:
    """Draw a deterministic sample stratified across entity resolution status and award volume tiers."""
    if len(df) <= n_samples:
        return df.copy()

    work = pd.DataFrame(index=df.index)
    work["_res"] = classify_entity_resolution(df) if "bidder_entity_key" in df.columns else "unresolved"
    awards = pd.to_numeric(df.get("awards_received_count", 1), errors="coerce").fillna(1.0)
    work["_tier"] = pd.cut(
        awards,
        bins=[-1, 1, 3, 10, 50, float("inf")],
        labels=["1", "2_3", "4_10", "11_50", "51p"],
    ).astype(str)
    work["_stratum"] = work["_res"] + "|" + work["_tier"]

    rng = np.random.default_rng(random_state)
    counts = work["_stratum"].value_counts()
    sampled_indices: list[int] = []
    for stratum, cnt in counts.items():
        take = max(1, int(round((cnt / len(work)) * n_samples)))
        pool = work.index[work["_stratum"] == stratum].to_numpy()
        take = min(take, len(pool))
        chosen = rng.choice(pool, size=take, replace=False)
        sampled_indices.extend(chosen.tolist())

    if len(sampled_indices) > n_samples:
        sampled_indices = rng.choice(sampled_indices, size=n_samples, replace=False).tolist()
    elif len(sampled_indices) < n_samples:
        remaining = np.setdiff1d(work.index.to_numpy(), np.array(sampled_indices))
        extra = rng.choice(remaining, size=min(n_samples - len(sampled_indices), len(remaining)), replace=False)
        sampled_indices.extend(extra.tolist())

    return df.loc[sorted(sampled_indices)].copy()
