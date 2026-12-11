# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Phase 5.6: Robust statistical anomaly detector baseline (MAD Z-score, IQR, and 99th percentile)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class StatisticalBaselineConfig:
    """Configurable thresholds for robust statistical anomaly detection."""

    z_threshold: float = 3.5
    iqr_multiplier: float = 1.5
    percentile: float = 99.0
    contamination: float = 0.03
    use_calibrated_quantile_threshold: bool = True


@dataclass
class StatisticalAnomalyDetector:
    """Scale-robust statistical baseline operating on preprocessed features (median/MAD + IQR + percentile).

    Aggregate score formula (documented & deterministic):
        Let `z_i = 0.6745 * |x_i - median_i| / scale_i` where `scale_i` uses `MAD_i`
        (falling back cleanly to `IQR_i / 1.349` or `1.0` when `MAD_i == 0` so zero-MAD features
        never produce division-by-zero).
        `anomaly_score = 0.5 * max_i(z_i) + 0.5 * mean(top_3(z_i))`
    Higher score always means more statistically unusual.
    """

    feature_names: list[str]
    config: StatisticalBaselineConfig = field(default_factory=StatisticalBaselineConfig)

    medians_: np.ndarray = field(default_factory=lambda: np.array([]), init=False)
    mads_: np.ndarray = field(default_factory=lambda: np.array([]), init=False)
    scales_: np.ndarray = field(default_factory=lambda: np.array([]), init=False)
    q1_: np.ndarray = field(default_factory=lambda: np.array([]), init=False)
    q3_: np.ndarray = field(default_factory=lambda: np.array([]), init=False)
    iqr_: np.ndarray = field(default_factory=lambda: np.array([]), init=False)
    p99_: np.ndarray = field(default_factory=lambda: np.array([]), init=False)
    active_mask_: np.ndarray = field(default_factory=lambda: np.array([], dtype=bool), init=False)
    threshold_: float = field(default=3.5, init=False)
    is_fitted_: bool = field(default=False, init=False)

    def fit(self, X: np.ndarray) -> "StatisticalAnomalyDetector":
        if X.ndim != 2 or X.shape[1] != len(self.feature_names):
            raise ValueError(f"Expected X with {len(self.feature_names)} columns, got shape {X.shape}")

        self.medians_ = np.nanmedian(X, axis=0)
        abs_dev = np.abs(X - self.medians_)
        self.mads_ = np.nanmedian(abs_dev, axis=0)
        self.q1_ = np.nanpercentile(X, 25, axis=0)
        self.q3_ = np.nanpercentile(X, 75, axis=0)
        self.iqr_ = self.q3_ - self.q1_
        self.p99_ = np.nanpercentile(X, self.config.percentile, axis=0)

        # Fallback scale when MAD == 0 (common on discrete counts like unique_categories_count):
        # use IQR / 1.349 if IQR > 0, else mark zero-spread features cleanly or unit fallback.
        scales = np.where(self.mads_ > 1e-9, self.mads_, np.where(self.iqr_ > 1e-9, self.iqr_ / 1.349, 0.0))
        self.active_mask_ = scales > 1e-9
        self.scales_ = np.where(self.active_mask_, scales, 1.0)
        self.is_fitted_ = True

        train_scores = self.score_samples(X)
        if self.config.use_calibrated_quantile_threshold:
            q_pct = (1.0 - self.config.contamination) * 100.0
            self.threshold_ = float(np.percentile(train_scores, q_pct))
        else:
            self.threshold_ = float(self.config.z_threshold)
        return self

    def compute_robust_z_matrix(self, X: np.ndarray) -> np.ndarray:
        if not self.is_fitted_:
            raise RuntimeError("StatisticalAnomalyDetector must be fitted before scoring.")
        z = 0.6745 * np.abs(X - self.medians_) / self.scales_
        # Zero out constant / zero-scale columns so they never inject noise
        z = np.where(self.active_mask_, z, 0.0)
        return np.nan_to_num(z, nan=0.0, posinf=0.0, neginf=0.0)

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        """Compute continuous non-negative anomaly score (higher = more unusual)."""
        z = self.compute_robust_z_matrix(X)
        if z.shape[1] == 0:
            return np.zeros(z.shape[0], dtype=np.float64)
        k = min(3, z.shape[1])
        top_k = np.sort(z, axis=1)[:, -k:]
        max_z = top_k[:, -1]
        mean_top_k = top_k.mean(axis=1)
        return (0.5 * max_z) + (0.5 * mean_top_k)

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Return boolean anomaly mask using `threshold_`."""
        return self.score_samples(X) >= self.threshold_

    def explain_row(self, x_row: np.ndarray, top_n: int = 5) -> list[dict[str, Any]]:
        """Identify which features exceed robust-Z, IQR, or p99 thresholds for one row."""
        row_2d = np.atleast_2d(x_row)
        z_row = self.compute_robust_z_matrix(row_2d)[0]
        vals = row_2d[0]

        contributors: list[dict[str, Any]] = []
        for idx, fname in enumerate(self.feature_names):
            if not self.active_mask_[idx]:
                continue
            v = float(vals[idx])
            iqr_val = float(self.iqr_[idx])
            iqr_flag = bool(
                iqr_val > 1e-9
                and (v > float(self.q3_[idx]) + self.config.iqr_multiplier * iqr_val or v < float(self.q1_[idx]) - self.config.iqr_multiplier * iqr_val)
            )
            p99_flag = bool(v >= float(self.p99_[idx]))
            z_val = float(z_row[idx])
            contributors.append(
                {
                    "feature_name": fname,
                    "robust_z": round(z_val, 4),
                    "iqr_outlier": iqr_flag,
                    "above_p99": p99_flag,
                    "zero_mad_fallback": bool(self.mads_[idx] <= 1e-9),
                }
            )
        contributors.sort(key=lambda item: item["robust_z"], reverse=True)
        return contributors[:top_n]
