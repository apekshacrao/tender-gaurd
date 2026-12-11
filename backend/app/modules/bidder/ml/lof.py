# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Phase 5.5: Scalable stratified-novelty Local Outlier Factor (LOF) anomaly detector."""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any

import numpy as np
from sklearn.neighbors import LocalOutlierFactor


@dataclass(frozen=True)
class LOFConfig:
    """Hyperparameter configuration for scalable LOF (`novelty=True` on stratified reference sample)."""

    n_neighbors: int = 35
    algorithm: str = "kd_tree"
    metric: str = "minkowski"
    p: int = 2
    contamination: float = 0.03
    max_train_samples: int = 50_000
    batch_size: int = 50_000
    deduplicate_reference: bool = True
    random_state: int = 42
    n_jobs: int = -1


def deduplicate_transformed_matrix(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return unique rows (preserving first-seen deterministic order) and their source indices."""
    X_c = np.ascontiguousarray(X, dtype=np.float64)
    if len(X_c) == 0:
        return X_c, np.array([], dtype=np.int64)
    row_view = X_c.view(np.dtype((np.void, X_c.dtype.itemsize * X_c.shape[1]))).ravel()
    _, first_idx = np.unique(row_view, return_index=True)
    sorted_idx = np.sort(first_idx).astype(np.int64)
    return X_c[sorted_idx], sorted_idx


@dataclass
class LOFNoveltyDetector:
    """LOF fitted in `novelty=True` mode on a deduplicated stratified subset, batch-scoring full data.

    Documented scalability & stability rationale:
        1) Exact all-pairs LOF on 880,829 records scales poorly in distance-graph memory and time.
        2) Duplicate feature vectors (>= n_neighbors identical copies in the reference index) cause
           k-distance == 0, local reachability density -> 1e10, and score explosions up to ~1e10 for
           nearby distinct bidders. Fitting the kd_tree index on deduplicated reference profiles
           (`deduplicate_reference=True`) eliminates zero-distance k-neighborhood collapse while
           preserving all 880,829 bidders for downstream scoring.
    """

    feature_names: list[str]
    config: LOFConfig = field(default_factory=LOFConfig)
    model_: LocalOutlierFactor = field(init=False)
    threshold_: float = field(default=1.5, init=False)
    train_sample_count_: int = field(default=0, init=False)
    deduplicated_removed_count_: int = field(default=0, init=False)
    zero_kth_distance_count_: int = field(default=0, init=False)
    train_duration_seconds_: float = field(default=0.0, init=False)
    is_fitted_: bool = field(default=False, init=False)

    def fit(self, X_train: np.ndarray) -> "LOFNoveltyDetector":
        t0 = time.perf_counter()
        raw_rows = X_train.shape[0]
        if self.config.deduplicate_reference and raw_rows > 0:
            X_fit, _ = deduplicate_transformed_matrix(X_train)
            self.deduplicated_removed_count_ = int(raw_rows - X_fit.shape[0])
        else:
            X_fit = np.ascontiguousarray(X_train, dtype=np.float64)
            self.deduplicated_removed_count_ = 0

        n_rows = X_fit.shape[0]
        if n_rows < 2:
            raise ValueError("LOF requires at least 2 distinct training records.")
        effective_k = min(self.config.n_neighbors, max(1, n_rows - 1))
        self.model_ = LocalOutlierFactor(
            n_neighbors=effective_k,
            algorithm=self.config.algorithm,
            metric=self.config.metric,
            p=self.config.p,
            contamination=self.config.contamination,
            novelty=True,
            n_jobs=self.config.n_jobs,
        )
        self.model_.fit(X_fit)
        dists, _ = self.model_.kneighbors(X_fit, n_neighbors=effective_k)
        self.zero_kth_distance_count_ = int((dists[:, -1] <= 0.0).sum())
        # In sklearn LOF (`novelty=True`): `score_samples(X)` returns `-LOF(X)` (higher = more normal).
        # Inverting sign (`anomaly_score = -score_samples(X)`) maps directly to LOF factor (~1 normal, >1 unusual).
        self.threshold_ = float(-self.model_.offset_)
        self.train_sample_count_ = int(n_rows)
        self.train_duration_seconds_ = round(time.perf_counter() - t0, 4)
        self.is_fitted_ = True
        return self

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        if not self.is_fitted_:
            raise RuntimeError("LOFNoveltyDetector must be fitted before scoring.")
        n = X.shape[0]
        if n == 0:
            return np.empty(0, dtype=np.float64)
        batch_sz = max(1, self.config.batch_size)
        if n <= batch_sz:
            out = (-self.model_.score_samples(X)).astype(np.float64)
        else:
            out = np.empty(n, dtype=np.float64)
            for start in range(0, n, batch_sz):
                end = min(n, start + batch_sz)
                out[start:end] = -self.model_.score_samples(X[start:end])
        if not np.all(np.isfinite(out)):
            raise RuntimeError("LOF produced non-finite anomaly scores.")
        return out

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self.score_samples(X) >= self.threshold_

    def explain_row_perturbation(self, x_row: np.ndarray, top_n: int = 5) -> list[dict[str, Any]]:
        """Non-causal coordinate perturbation sensitivity around the nearest neighborhood."""
        if not self.is_fitted_:
            return []
        row_2d = np.atleast_2d(x_row).astype(np.float64)
        base_score = float(self.score_samples(row_2d)[0])
        perturbed = np.repeat(row_2d, len(self.feature_names), axis=0)
        for i in range(len(self.feature_names)):
            perturbed[i, i] = 0.0
        scores = self.score_samples(perturbed)
        items = [
            {
                "feature_name": fname,
                "score_delta_when_centered": round(base_score - float(scores[i]), 6),
                "scaled_value": round(float(row_2d[0, i]), 4),
            }
            for i, fname in enumerate(self.feature_names)
        ]
        items.sort(key=lambda item: abs(item["score_delta_when_centered"]), reverse=True)
        return items[:top_n]
