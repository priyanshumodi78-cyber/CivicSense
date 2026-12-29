"""Safe model artifact registry preventing arbitrary path traversal."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any

from app.core.config import get_settings
from app.ml.config import (
    DEV_NLP_VERSION,
    DEV_SEVERITY_VERSION,
    DEV_VISION_VERSION,
    get_model_dir,
)

# Restrict artifact names to safe basenames without directory separators or traversal.
_SAFE_ARTIFACT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


@dataclass(frozen=True)
class ModelStatus:
    """Publicly safe model metadata (never exposes internal filesystem paths)."""

    component: str
    model_version: str
    mode: str  # "trained" | "development_baseline" | "unavailable"
    architecture: str
    artifact_loaded: bool
    dataset_trained_on: str | None = None
    notes: str = ""


def resolve_safe_artifact(filename: str | None) -> Path | None:
    """Resolve an artifact strictly inside ML_MODEL_DIR; reject path traversal."""
    if not filename:
        return None
    cleaned = filename.strip()
    if not _SAFE_ARTIFACT_NAME.match(cleaned) or ".." in cleaned:
        return None
    model_dir = get_model_dir()
    candidate = (model_dir / cleaned).resolve()
    if candidate.parent != model_dir or not candidate.is_file():
        return None
    return candidate


def load_artifact_metadata(artifact_path: Path) -> dict[str, Any]:
    """Read optional sidecar JSON metadata (`<artifact>.meta.json`) if present."""
    meta_path = Path(f"{artifact_path}.meta.json")
    if not meta_path.is_file():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def list_registered_models() -> list[ModelStatus]:
    """Report truthful readiness status for Vision, NLP, and Severity components."""
    settings = get_settings()
    statuses: list[ModelStatus] = []

    vision_path = resolve_safe_artifact(settings.ML_VISION_CHECKPOINT)
    if vision_path is not None:
        meta = load_artifact_metadata(vision_path)
        statuses.append(
            ModelStatus(
                component="vision",
                model_version=str(meta.get("model_version") or settings.ML_MODEL_VERSION or "custom-vision"),
                mode="trained",
                architecture=str(meta.get("architecture") or settings.ML_VISION_ARCH),
                artifact_loaded=True,
                dataset_trained_on=meta.get("dataset_name"),
                notes="Configured checkpoint file found inside ML_MODEL_DIR.",
            )
        )
    else:
        statuses.append(
            ModelStatus(
                component="vision",
                model_version=DEV_VISION_VERSION,
                mode="development_baseline" if settings.ML_DEV_BASELINE_ENABLED else "unavailable",
                architecture=settings.ML_VISION_ARCH,
                artifact_loaded=False,
                notes="No trained PyTorch checkpoint configured. Image validation and preprocessing are active; category prediction is NOT performed by an untrained CNN.",
            )
        )

    nlp_path = resolve_safe_artifact(settings.ML_NLP_ARTIFACT)
    if nlp_path is not None:
        meta = load_artifact_metadata(nlp_path)
        statuses.append(
            ModelStatus(
                component="nlp",
                model_version=str(meta.get("model_version") or "custom-nlp"),
                mode="trained",
                architecture=str(meta.get("architecture") or "tfidf_logreg"),
                artifact_loaded=True,
                dataset_trained_on=meta.get("dataset_name"),
                notes="Configured Scikit-learn pipeline found inside ML_MODEL_DIR.",
            )
        )
    else:
        statuses.append(
            ModelStatus(
                component="nlp",
                model_version=DEV_NLP_VERSION,
                mode="development_baseline" if settings.ML_DEV_BASELINE_ENABLED else "unavailable",
                architecture="keyword_phrase_baseline",
                artifact_loaded=False,
                notes="No trained TF-IDF artifact configured. Development baseline uses transparent keyword/phrase matching (NOT a trained NLP model).",
            )
        )

    sev_path = resolve_safe_artifact(settings.ML_SEVERITY_ARTIFACT)
    if sev_path is not None:
        meta = load_artifact_metadata(sev_path)
        statuses.append(
            ModelStatus(
                component="severity",
                model_version=str(meta.get("model_version") or "custom-severity"),
                mode="trained",
                architecture=str(meta.get("architecture") or "sklearn_classifier"),
                artifact_loaded=True,
                dataset_trained_on=meta.get("dataset_name"),
                notes="Configured severity artifact found inside ML_MODEL_DIR.",
            )
        )
    else:
        statuses.append(
            ModelStatus(
                component="severity",
                model_version=DEV_SEVERITY_VERSION,
                mode="development_baseline" if settings.ML_DEV_BASELINE_ENABLED else "unavailable",
                architecture="provisional_heuristic_baseline",
                artifact_loaded=False,
                notes="Provisional transparent heuristic estimator; requires human review and must never auto-reject or deprioritize complaints.",
            )
        )

    return statuses
