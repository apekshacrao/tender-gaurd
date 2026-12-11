# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Standardized output schemas for Stage 5 anomaly predictions, metadata, and run logs."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class BidderAnomalyPrediction(BaseModel):
    """Consistent Stage 5 output record suitable for consumption by Stage 6."""

    bidder_id: str
    entity_resolution_status: str  # "resolved" | "needs_review" | "unresolved"
    model_name: str
    model_version: str
    feature_version: str
    anomaly_score: float = Field(..., description="Continuous anomaly score (higher = more unusual)")
    is_anomaly: bool
    threshold: float
    scored_at: str
    input_feature_count: int
    missing_feature_count: int
    data_completeness: float
    input_features: dict[str, Optional[float]] = Field(default_factory=dict)
    feature_contributions: list[dict[str, Any]] = Field(default_factory=list)
    model_metadata: dict[str, Any] = Field(default_factory=dict)
    attribution_note: str = (
        "Non-causal marginal coordinate perturbation sensitivity on preprocessed features; "
        "correlated features share effect."
    )
    limitation_note: str = (
        "Unsupervised anomaly scores reflect statistical deviation from observed procurement peers, "
        "NOT proof or probability of fraud or collusion."
    )


class ModelMetadata(BaseModel):
    """Versioned metadata stored alongside every trained Stage 5 model artifact."""

    model_name: str
    model_version: str
    feature_version: str
    preprocessing_version: str
    model_status: str = "validated_for_statistical_anomaly_screening"
    trained_at: str
    training_record_count: int
    scoring_record_count: Optional[int] = None
    entity_resolution_coverage: dict[str, int] = Field(default_factory=dict)
    feature_list: list[str] = Field(default_factory=list)
    excluded_features: list[str] = Field(default_factory=list)
    hyperparameters: dict[str, Any] = Field(default_factory=dict)
    random_seed: int = 42
    score_convention: str = "higher_means_more_anomalous"
    threshold: float
    evaluation_metrics: dict[str, Any] = Field(default_factory=dict)
    git_commit: Optional[str] = None
    python_version: str
    sklearn_version: str
    artifact_checksums: dict[str, str] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)


class BatchInferenceSummary(BaseModel):
    """Summary returned after batch scoring the bidder feature dataset."""

    model_name: str
    model_version: str
    feature_version: str
    total_scored: int
    flagged_count: int
    flagged_pct: float
    duration_seconds: float
    output_path: str
