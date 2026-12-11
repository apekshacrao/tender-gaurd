# Owner: Vishal | Module: Bidder ML (Stage 5)
"""Phase 5.9: Checksum-verified, versioned model artifact registry."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import platform
import subprocess
from typing import Any, Optional

import joblib
import sklearn

from app.modules.bidder.ml.schemas import ModelMetadata
from app.modules.bidder.pipeline.config import BACKEND_DIR

DEFAULT_REGISTRY_ROOT = BACKEND_DIR / "models" / "bidder_intelligence"


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def current_git_commit() -> Optional[str]:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(BACKEND_DIR.parent),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or None
    except Exception:
        return None


class ModelRegistryError(RuntimeError):
    """Raised when a model artifact is missing, incompatible, or fails checksum verification."""


class ModelRegistry:
    """Manages immutable versioned Stage 5 model artifacts + SHA-256 verification."""

    def __init__(self, root: Optional[Path] = None) -> None:
        self.root = Path(root or DEFAULT_REGISTRY_ROOT)
        self.root.mkdir(parents=True, exist_ok=True)
        self.registry_file = self.root / "registry.json"

    def _read_manifest(self) -> dict[str, Any]:
        if not self.registry_file.exists():
            return {"active_versions": {}, "models": {}}
        try:
            return json.loads(self.registry_file.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ModelRegistryError(f"Corrupt registry manifest: {exc}") from exc

    def _write_manifest(self, payload: dict[str, Any]) -> None:
        tmp = self.registry_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self.registry_file)

    def register_model(
        self,
        *,
        model_name: str,
        model_version: str,
        model_obj: Any,
        preprocessor_obj: Any,
        metadata: ModelMetadata,
        set_active: bool = True,
        allow_overwrite: bool = False,
    ) -> ModelMetadata:
        version_dir = self.root / model_name / model_version
        if version_dir.exists() and not allow_overwrite:
            raise ModelRegistryError(
                f"Model version '{model_name}:{model_version}' already exists; create a new version instead of overwriting."
            )
        version_dir.mkdir(parents=True, exist_ok=True)

        model_file = version_dir / "model.joblib"
        prep_file = version_dir / "preprocessor.joblib"
        meta_file = version_dir / "metadata.json"

        joblib.dump(model_obj, model_file, compress=3)
        joblib.dump(preprocessor_obj, prep_file, compress=3)

        checksums = {
            "model.joblib": compute_sha256(model_file),
            "preprocessor.joblib": compute_sha256(prep_file),
        }
        updated_meta = metadata.model_copy(
            update={
                "artifact_checksums": checksums,
                "git_commit": metadata.git_commit or current_git_commit(),
                "python_version": metadata.python_version or platform.python_version(),
                "sklearn_version": metadata.sklearn_version or sklearn.__version__,
            }
        )
        meta_file.write_text(updated_meta.model_dump_json(indent=2), encoding="utf-8")

        manifest = self._read_manifest()
        manifest.setdefault("models", {}).setdefault(model_name, {})[model_version] = {
            "trained_at": updated_meta.trained_at,
            "feature_version": updated_meta.feature_version,
            "training_record_count": updated_meta.training_record_count,
            "model_bytes": int(model_file.stat().st_size),
            "preprocessor_bytes": int(prep_file.stat().st_size),
        }
        if set_active or model_name not in manifest.get("active_versions", {}):
            manifest.setdefault("active_versions", {})[model_name] = model_version
        self._write_manifest(manifest)
        return updated_meta

    def resolve_version(self, model_name: str, version: Optional[str] = None) -> str:
        manifest = self._read_manifest()
        if version is not None:
            if version not in manifest.get("models", {}).get(model_name, {}):
                if not (self.root / model_name / version / "metadata.json").exists():
                    raise ModelRegistryError(f"Unknown model version '{model_name}:{version}'")
            return version
        active = manifest.get("active_versions", {}).get(model_name)
        if not active:
            raise ModelRegistryError(f"No active version registered for model '{model_name}'")
        return str(active)

    def list_models(self) -> dict[str, Any]:
        manifest = self._read_manifest()
        return {
            "active_versions": manifest.get("active_versions", {}),
            "models": manifest.get("models", {}),
        }

    def get_metadata(self, model_name: str, version: Optional[str] = None) -> ModelMetadata:
        resolved = self.resolve_version(model_name, version)
        meta_file = self.root / model_name / resolved / "metadata.json"
        if not meta_file.exists():
            raise ModelRegistryError(f"Missing metadata for '{model_name}:{resolved}'")
        try:
            return ModelMetadata.model_validate_json(meta_file.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ModelRegistryError(f"Corrupt metadata for '{model_name}:{resolved}': {exc}") from exc

    def load_artifacts(
        self, model_name: str, version: Optional[str] = None
    ) -> tuple[Any, Any, ModelMetadata]:
        meta = self.get_metadata(model_name, version)
        version_dir = self.root / model_name / meta.model_version
        model_file = version_dir / "model.joblib"
        prep_file = version_dir / "preprocessor.joblib"

        for fname, fp in (("model.joblib", model_file), ("preprocessor.joblib", prep_file)):
            if not fp.exists():
                raise ModelRegistryError(f"Missing artifact '{fname}' for '{model_name}:{meta.model_version}'")
            expected = meta.artifact_checksums.get(fname)
            actual = compute_sha256(fp)
            if not expected or expected != actual:
                raise ModelRegistryError(
                    f"Checksum verification failed for '{model_name}:{meta.model_version}/{fname}'"
                )

        if meta.sklearn_version.split(".")[:2] != sklearn.__version__.split(".")[:2]:
            raise ModelRegistryError(
                f"Incompatible scikit-learn major.minor ({meta.sklearn_version} vs {sklearn.__version__})"
            )

        try:
            model_obj = joblib.load(model_file)
            prep_obj = joblib.load(prep_file)
        except Exception as exc:
            raise ModelRegistryError(
                f"Failed loading artifacts for '{model_name}:{meta.model_version}': {exc}"
            ) from exc

        prep_features = list(getattr(prep_obj, "active_features_", []))
        if prep_features != list(meta.feature_list):
            raise ModelRegistryError(
                f"Feature schema mismatch for '{model_name}:{meta.model_version}': "
                f"preprocessor has {len(prep_features)} features vs metadata {len(meta.feature_list)}"
            )
        prep_ver = getattr(prep_obj, "preprocessing_version", None)
        if prep_ver != meta.preprocessing_version:
            raise ModelRegistryError(
                f"Preprocessing version mismatch for '{model_name}:{meta.model_version}': "
                f"'{prep_ver}' != '{meta.preprocessing_version}'"
            )
        return model_obj, prep_obj, meta
