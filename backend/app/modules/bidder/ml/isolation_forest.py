# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Phase 5.4: Isolation Forest model trainer and unified anomaly scoring wrapper."""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest


@dataclass(frozen=True)
class IsolationForestConfig:
    """Hyperparameter configuration for Isolation Forest."""

    n_estimators: int = 200
    max_samples: int | float | str = 2048
    contamination: float = 0.03
    max_features: float = 1.0
    bootstrap: bool = False
    random_state: int = 42
    n_jobs: int = -1


@dataclass
class IsolationForestDetector:
    """Sklearn IsolationForest wrapper normalizing `anomaly_score = -score_samples(X)` (higher = more anomalous)."""

    feature_names: list[str]
    config: IsolationForestConfig = field(default_factory=IsolationForestConfig)
    model_: IsolationForest = field(init=False)
    threshold_: float = field(default=0.5, init=False)
    train_duration_seconds_: float = field(default=0.0, init=False)
    is_fitted_: bool = field(default=False, init=False)

    def fit(self, X: np.ndarray) -> "IsolationForestDetector":
        t0 = time.perf_counter()
        n_samples = X.shape[0]
        effective_max_samples = (
            min(int(self.config.max_samples), n_samples)
            if isinstance(self.config.max_samples, int)
            else self.config.max_samples
        )
        self.model_ = IsolationForest(
            n_estimators=self.config.n_estimators,
            max_samples=effective_max_samples,
            contamination=self.config.contamination,
            max_features=self.config.max_features,
            bootstrap=self.config.bootstrap,
            random_state=self.config.random_state,
            n_jobs=self.config.n_jobs,
        )
        self.model_.fit(X)
        # In sklearn IsolationForest: decision_function(X) = score_samples(X) - offset_.
        # Negative values of decision_function are outliers (`predict == -1`), so
        # anomaly_score = -score_samples(X) and threshold = -offset_ gives `anomaly_score >= threshold`.
        self.threshold_ = float(-self.model_.offset_)
        self.train_duration_seconds_ = round(time.perf_counter() - t0, 4)
        self.is_fitted_ = True
        return self

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        if not self.is_fitted_:
            raise RuntimeError("IsolationForestDetector must be fitted before scoring.")
        return (-self.model_.score_samples(X)).astype(np.float64)

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self.score_samples(X) >= self.threshold_

    def explain_row_perturbation(self, x_row: np.ndarray, top_n: int = 5) -> list[dict[str, Any]]:
        """Non-causal perturbation check: measure score change when each feature is reset to 0 (median)."""
        if not self.is_fitted_:
            return []
        row_2d = np.atleast_2d(x_row).astype(np.float64)
        base_score = float(self.score_samples(row_2d)[0])
        perturbed_batch = np.repeat(row_2d, len(self.feature_names), axis=0)
        for i in range(len(self.feature_names)):
            perturbed_batch[i, i] = 0.0  # RobustScaler median center
        perturbed_scores = self.score_samples(perturbed_batch)
        contributions = [
            {
                "feature_name": fname,
                "score_delta_when_centered": round(base_score - float(perturbed_scores[i]), 6),
                "scaled_value": round(float(row_2d[0, i]), 4),
            }
            for i, fname in enumerate(self.feature_names)
        ]
        contributions.sort(key=lambda item: abs(item["score_delta_when_centered"]), reverse=True)
        return contributions[:top_n]
