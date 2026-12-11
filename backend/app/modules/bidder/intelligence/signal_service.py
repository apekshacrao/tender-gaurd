# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""Phase 6.2: Validated ML signal integrator enforcing Stage 5.1 model & version restrictions."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import math
from typing import Any, Mapping, Optional

from app.modules.bidder.intelligence.schemas import (
    ModelAgreementSummary,
    ModelSignal,
    ModelSignalState,
)
from app.modules.bidder.ml.feature_audit import PRIMARY_MODEL_FEATURES
from app.modules.bidder.ml.inference import predict_bidder
from app.modules.bidder.ml.registry import ModelRegistry, ModelRegistryError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PermittedModelSpec:
    """Stage 5.1 approved model version & authority contract."""

    model_name: str
    permitted_version: str
    role: str  # "primary" | "supporting" | "experimental_secondary"
    forbidden_versions: tuple[str, ...] = ()


# Mandatory Stage 5.1 binding restrictions (Section 3.1):
# - isolation_forest v1.0.0: Primary ML signal
# - statistical_baseline v1.0.0: Supporting benchmark
# - lof v1.1.0: Experimental secondary signal ONLY
# - lof v1.0.0: Strictly forbidden (zero-distance numerical instability)
PERMITTED_MODEL_SPECS: tuple[PermittedModelSpec, ...] = (
    PermittedModelSpec(
        model_name="isolation_forest",
        permitted_version="v1.0.0",
        role="primary",
    ),
    PermittedModelSpec(
        model_name="statistical_baseline",
        permitted_version="v1.0.0",
        role="supporting",
    ),
    PermittedModelSpec(
        model_name="lof",
        permitted_version="v1.1.0",
        role="experimental_secondary",
        forbidden_versions=("v1.0.0",),
    ),
)

FORBIDDEN_MODEL_VERSIONS: dict[str, set[str]] = {
    "lof": {"v1.0.0"},
}


class ForbiddenModelVersionError(ValueError):
    """Raised if restricted legacy version lof:v1.0.0 is requested in Stage 6."""


def _extract_model_inputs(feature_row: Mapping[str, Any]) -> dict[str, Any]:
    return {col: feature_row.get(col) for col in PRIMARY_MODEL_FEATURES}


class ValidatedMLSignalService:
    """Retrieves and validates Stage 5/5.1 anomaly signals via existing ModelRegistry & predict_bidder."""

    def __init__(self, registry: Optional[ModelRegistry] = None) -> None:
        self.registry = registry

    def score_bidder_models(
        self,
        feature_row: Mapping[str, Any],
        *,
        entity_resolution_status: str,
        requested_versions: Optional[Mapping[str, str]] = None,
    ) -> tuple[list[ModelSignal], ModelAgreementSummary]:
        """Score one bidder across all Stage 5.1 permitted models without touching LOF v1.0.0."""
        if requested_versions:
            for m_name, ver in requested_versions.items():
                if ver in FORBIDDEN_MODEL_VERSIONS.get(m_name, set()):
                    raise ForbiddenModelVersionError(
                        f"Model '{m_name}:{ver}' is forbidden in Stage 6 due to Stage 5.1 numerical instability."
                    )

        reg = self.registry or ModelRegistry()
        bidder_id = str(feature_row.get("bidder_entity_key") or "unknown")
        inputs = _extract_model_inputs(feature_row)

        signals: list[ModelSignal] = []
        for spec in PERMITTED_MODEL_SPECS:
            target_version = (requested_versions or {}).get(spec.model_name, spec.permitted_version)
            if target_version in spec.forbidden_versions:
                signals.append(
                    ModelSignal(
                        model_name=spec.model_name,
                        model_version=target_version,
                        role=spec.role,  # type: ignore[arg-type]
                        model_status="restricted_zero_distance_instability",
                        signal_state="restricted",
                        notes=[f"Blocked restricted legacy model {spec.model_name}:{target_version}."],
                    )
                )
                continue

            signal = self._evaluate_single_model(
                spec=spec,
                target_version=target_version,
                inputs=inputs,
                bidder_id=bidder_id,
                entity_resolution_status=entity_resolution_status,
                registry=reg,
            )
            signals.append(signal)

        agreement = summarize_model_agreement(signals)
        return signals, agreement

    def _evaluate_single_model(
        self,
        *,
        spec: PermittedModelSpec,
        target_version: str,
        inputs: Mapping[str, Any],
        bidder_id: str,
        entity_resolution_status: str,
        registry: ModelRegistry,
    ) -> ModelSignal:
        try:
            pred = predict_bidder(
                bidder_features=inputs,
                model_name=spec.model_name,
                version=target_version,
                entity_resolution_status=entity_resolution_status,
                bidder_id=bidder_id,
                registry=registry,
            )
        except ModelRegistryError as exc:
            logger.warning("Registered model '%s:%s' unavailable: %s", spec.model_name, target_version, exc)
            return ModelSignal(
                model_name=spec.model_name,
                model_version=target_version,
                role=spec.role,  # type: ignore[arg-type]
                model_status="unavailable",
                signal_state="unavailable",
                notes=[f"Artifact unavailable or checksum-failed: {exc}"],
            )
        except Exception as exc:
            logger.warning("Scoring failed for '%s:%s': %s", spec.model_name, target_version, exc)
            return ModelSignal(
                model_name=spec.model_name,
                model_version=target_version,
                role=spec.role,  # type: ignore[arg-type]
                model_status="invalid",
                signal_state="invalid",
                notes=[f"Model inference failed cleanly: {exc}"],
            )

        score = float(pred.anomaly_score)
        threshold = float(pred.threshold)
        if not math.isfinite(score) or not math.isfinite(threshold):
            return ModelSignal(
                model_name=spec.model_name,
                model_version=pred.model_version,
                role=spec.role,  # type: ignore[arg-type]
                model_status="invalid",
                signal_state="invalid",
                notes=["Non-finite anomaly score or threshold rejected."],
            )

        model_status = str(pred.model_metadata.get("model_status") or "validated_for_statistical_anomaly_screening")
        signal_state: ModelSignalState = "experimental" if spec.role == "experimental_secondary" else "available"

        notes: list[str] = []
        if spec.role == "experimental_secondary":
            notes.append(
                "Experimental complementary local-density signal (LOF v1.1.0); moderate reference-sample seed stability (r~0.62)."
            )
        if spec.model_name == "statistical_baseline":
            notes.append("Supporting MAD Z-score + IQR/P99 benchmark.")

        return ModelSignal(
            model_name=pred.model_name,
            model_version=pred.model_version,
            role=spec.role,  # type: ignore[arg-type]
            model_status=model_status,
            signal_state=signal_state,
            feature_schema_version=pred.feature_version,
            anomaly_score=score,
            threshold=threshold,
            is_anomaly=bool(pred.is_anomaly),
            scored_at=pred.scored_at,
            feature_contributions=list(pred.feature_contributions),
            notes=notes,
        )


def summarize_model_agreement(signals: list[ModelSignal]) -> ModelAgreementSummary:
    """Summarize validated model agreement without turning agreement into fraud probability."""
    by_name = {s.model_name: s for s in signals}
    usable_states = {"available", "experimental"}
    available_models = [s.model_name for s in signals if s.signal_state in usable_states]
    flagged_by = [s.model_name for s in signals if s.signal_state in usable_states and s.is_anomaly is True]

    p_sig = by_name.get("isolation_forest")
    s_sig = by_name.get("statistical_baseline")
    e_sig = by_name.get("lof")

    p_flag = p_sig.is_anomaly if p_sig and p_sig.signal_state in usable_states else None
    s_flag = s_sig.is_anomaly if s_sig and s_sig.signal_state in usable_states else None
    e_flag = e_sig.is_anomaly if e_sig and e_sig.signal_state in usable_states else None

    if p_flag is None:
        status = "primary_unavailable"
        note = "Primary Isolation Forest signal is unavailable; missing predictions are not treated as normal behaviour."
    elif p_flag and s_flag:
        status = "primary_and_supporting_corroborated"
        note = "Primary Isolation Forest and Supporting Statistical Baseline both flagged statistical deviation."
    elif p_flag and s_flag is False:
        status = "primary_only"
        note = "Primary Isolation Forest flagged multivariate deviation; univariate Statistical Baseline did not exceed its cutoff."
    elif not p_flag and s_flag:
        status = "supporting_only"
        note = "Supporting Statistical Baseline flagged at least one extreme feature while Isolation Forest stayed below cutoff."
    elif not p_flag and (e_flag is True):
        status = "experimental_only"
        note = "Only experimental LOF v1.1.0 flagged local density deviation; neither primary nor supporting models flagged this profile."
    else:
        status = "no_model_flags"
        note = "Available models stayed below their statistical anomaly cutoffs."

    if e_flag is True and status not in {"experimental_only", "primary_unavailable"}:
        note += " Experimental LOF v1.1.0 also marked local-density deviation."
    elif e_sig and e_sig.signal_state in {"unavailable", "invalid", "restricted"}:
        note += " Experimental LOF signal unavailable/omitted without blocking evaluation."

    return ModelAgreementSummary(
        status=status,
        available_models=available_models,
        flagged_by=flagged_by,
        primary_flagged=p_flag,
        supporting_flagged=s_flag,
        experimental_flagged=e_flag,
        consensus_note=note,
    )
