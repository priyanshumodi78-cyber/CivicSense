"""Computer Vision inference wrapper with strict honesty when untrained."""

from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings
from app.ml.config import DEV_VISION_VERSION
from app.ml.registry.model_registry import load_artifact_metadata, resolve_safe_artifact
from app.ml.vision.preprocessing import (
    ImageValidationError,
    load_and_validate_image,
    preprocess_for_inference,
)


@dataclass(frozen=True)
class VisionPrediction:
    """Output of the Computer Vision inference module."""

    status: str  # "completed" | "skipped" | "unavailable" | "failed"
    mode: str  # "trained" | "development_baseline" | "unavailable"
    category: str | None = None
    confidence: float | None = None
    model_version: str = DEV_VISION_VERSION
    probabilities: dict[str, float] = field(default_factory=dict)
    quality: dict[str, Any] | None = None
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "mode": self.mode,
            "category": self.category,
            "confidence": self.confidence,
            "model_version": self.model_version,
            "probabilities": self.probabilities,
            "quality": self.quality,
            "warnings": self.warnings,
            "error": self.error,
        }


_cached_model: dict[str, tuple[Any, list[str], str]] = {}


def _load_trained_checkpoint() -> tuple[Any, list[str], str] | None:
    settings = get_settings()
    ckpt_path = resolve_safe_artifact(settings.ML_VISION_CHECKPOINT)
    if ckpt_path is None:
        return None

    cache_key = str(ckpt_path)
    if cache_key in _cached_model:
        return _cached_model[cache_key]

    import torch
    from app.ml.vision.model import build_vision_model

    device = torch.device(settings.ML_DEVICE or "cpu")
    ckpt = torch.load(ckpt_path, map_location=device)
    arch = ckpt.get("arch", settings.ML_VISION_ARCH)
    classes = [str(c) for c in ckpt["classes"]]
    model = build_vision_model(arch=arch, num_classes=len(classes), pretrained=False)
    model.load_state_dict(ckpt["state_dict"])
    model.to(device)
    model.eval()
    meta = load_artifact_metadata(ckpt_path)
    version = str(meta.get("model_version") or settings.ML_MODEL_VERSION or "custom-vision")
    bundle: tuple[Any, list[str], str] = (model, classes, version)
    _cached_model[cache_key] = bundle
    return bundle


def predict_image(image_bytes: bytes | None) -> VisionPrediction:
    """Validate and classify an image if a trained PyTorch checkpoint is configured.

    Never fabricates class predictions using an untrained CNN. When no checkpoint
    is configured, still validates image integrity & quality and reports
    `mode='development_baseline'`, `category=None`.
    """
    if not image_bytes:
        return VisionPrediction(
            status="skipped",
            mode="unavailable",
            model_version=DEV_VISION_VERSION,
            warnings=["No image attached to complaint."],
        )

    try:
        rgb, quality_report = load_and_validate_image(image_bytes)
    except ImageValidationError as exc:
        return VisionPrediction(
            status="failed",
            mode="unavailable",
            model_version=DEV_VISION_VERSION,
            error=str(exc),
        )

    quality_dict = {
        "format": quality_report.format,
        "width": quality_report.width,
        "height": quality_report.height,
        "mean_brightness": quality_report.mean_brightness,
        "is_low_light": quality_report.is_low_light,
        "is_overexposed": quality_report.is_overexposed,
        "is_low_contrast": quality_report.is_low_contrast,
    }

    settings = get_settings()
    ckpt_path = resolve_safe_artifact(settings.ML_VISION_CHECKPOINT)
    if ckpt_path is None:
        return VisionPrediction(
            status="unavailable",
            mode="development_baseline" if settings.ML_DEV_BASELINE_ENABLED else "unavailable",
            category=None,
            confidence=None,
            model_version=DEV_VISION_VERSION,
            quality=quality_dict,
            warnings=[
                *quality_report.warnings,
                "Image passed validation, but no trained PyTorch checkpoint is configured. "
                "Untrained CNN weights are intentionally not used for classification.",
            ],
        )

    try:
        import torch

        bundle = _load_trained_checkpoint()
        if bundle is None:
            return VisionPrediction(
                status="unavailable",
                mode="development_baseline" if settings.ML_DEV_BASELINE_ENABLED else "unavailable",
                model_version=DEV_VISION_VERSION,
                quality=quality_dict,
                warnings=[
                    *quality_report.warnings,
                    "Configured vision checkpoint could not be loaded safely.",
                ],
            )
        model, classes, version = bundle
        device = torch.device(settings.ML_DEVICE or "cpu")
        tensor = preprocess_for_inference(rgb).to(device)
        with torch.no_grad():
            logits = model(tensor)
            raw_probs = torch.softmax(logits, dim=1).squeeze(0).cpu().tolist()
        probs: list[float] = (
            [float(p) for p in raw_probs]
            if isinstance(raw_probs, list)
            else [float(raw_probs)]
        )
        prob_map = {cls: round(p, 4) for cls, p in zip(classes, probs)}
        best_idx = max(range(len(probs)), key=lambda i: probs[i])
        return VisionPrediction(
            status="completed",
            mode="trained",
            category=classes[best_idx],
            confidence=round(probs[best_idx], 4),
            model_version=version,
            probabilities=prob_map,
            quality=quality_dict,
            warnings=list(quality_report.warnings),
        )
    except Exception as exc:
        return VisionPrediction(
            status="failed",
            mode="trained",
            model_version=DEV_VISION_VERSION,
            quality=quality_dict,
            error=f"Vision inference failed safely: {type(exc).__name__}.",
        )
