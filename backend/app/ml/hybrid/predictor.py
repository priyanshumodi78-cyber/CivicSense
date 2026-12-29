"""Central Hybrid Prediction Engine orchestrating Vision, NLP, and Severity."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings
from app.ml.config import HYBRID_ENGINE_VERSION
from app.ml.hybrid.reconciliation import reconcile_predictions
from app.ml.nlp.predict import TextPrediction, predict_text
from app.ml.severity.predict import SeverityPrediction, estimate_severity
from app.ml.vision.predict import VisionPrediction, predict_image


@dataclass(frozen=True)
class HybridPredictionResult:
    predicted_category: str | None
    predicted_severity: str | None
    severity_uncertainty: str
    overall_confidence: float | None
    model_version: str
    prediction_mode: str  # "trained" | "development_baseline" | "unavailable"
    prediction_status: str  # "completed" | "partial" | "failed" | "unavailable"
    requires_human_review: bool
    disagreement: bool
    explanation: str
    image_prediction: dict[str, Any]
    text_prediction: dict[str, Any]
    severity_prediction: dict[str, Any]
    predicted_at: str
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "predicted_category": self.predicted_category,
            "predicted_severity": self.predicted_severity,
            "severity_uncertainty": self.severity_uncertainty,
            "overall_confidence": self.overall_confidence,
            "model_version": self.model_version,
            "prediction_mode": self.prediction_mode,
            "prediction_status": self.prediction_status,
            "requires_human_review": self.requires_human_review,
            "disagreement": self.disagreement,
            "explanation": self.explanation,
            "image_prediction": self.image_prediction,
            "text_prediction": self.text_prediction,
            "severity_prediction": self.severity_prediction,
            "predicted_at": self.predicted_at,
            "error_message": self.error_message,
        }


def run_hybrid_prediction(
    *,
    title: str | None,
    description: str | None,
    image_bytes: bytes | None = None,
    citizen_severity: str | None = None,
) -> HybridPredictionResult:
    """Execute Vision, NLP, reconciliation, and Severity pipelines safely."""
    settings = get_settings()
    timestamp = datetime.now(timezone.utc).isoformat()

    if not settings.ML_ENABLED:
        return HybridPredictionResult(
            predicted_category=None,
            predicted_severity=None,
            severity_uncertainty="high",
            overall_confidence=None,
            model_version=HYBRID_ENGINE_VERSION,
            prediction_mode="unavailable",
            prediction_status="unavailable",
            requires_human_review=True,
            disagreement=False,
            explanation="AI/ML predictions are currently disabled in configuration.",
            image_prediction={"status": "skipped", "mode": "unavailable"},
            text_prediction={"status": "skipped", "mode": "unavailable"},
            severity_prediction={"status": "skipped", "mode": "unavailable"},
            predicted_at=timestamp,
        )

    vision_pred: VisionPrediction = predict_image(image_bytes)
    text_pred: TextPrediction = predict_text(title, description)
    reconciled = reconcile_predictions(
        vision_pred=vision_pred,
        text_pred=text_pred,
        review_confidence_threshold=settings.ML_REVIEW_CONFIDENCE_THRESHOLD,
    )
    sev_pred: SeverityPrediction = estimate_severity(
        predicted_category=reconciled.predicted_category,
        description_text=f"{title or ''} {description or ''}",
        vision_pred=vision_pred,
        text_pred=text_pred,
        citizen_severity=citizen_severity,
    )

    modes = {vision_pred.mode, text_pred.mode, sev_pred.mode}
    if "trained" in modes and "development_baseline" not in modes:
        overall_mode = "trained"
    elif "development_baseline" in modes:
        overall_mode = "development_baseline"
    else:
        overall_mode = "unavailable"

    if reconciled.predicted_category is None:
        if vision_pred.status == "failed" or text_pred.status == "failed":
            overall_status = "failed"
        else:
            overall_status = "unavailable"
    elif vision_pred.status == "completed" and text_pred.status == "completed":
        overall_status = "completed"
    else:
        overall_status = "partial"

    explanation_parts = [reconciled.summary]
    if overall_mode == "development_baseline":
        explanation_parts.append(
            "Generated using explicitly marked development baselines (not calibrated trained models)."
        )
    if sev_pred.reasons:
        explanation_parts.append(sev_pred.reasons[0])
    if text_pred.matched_terms:
        explanation_parts.append(f"Matched text terms: {', '.join(text_pred.matched_terms[:5])}.")

    errors = [e for e in (vision_pred.error, text_pred.error) if e]
    error_message = "; ".join(errors) if errors else None

    return HybridPredictionResult(
        predicted_category=reconciled.predicted_category,
        predicted_severity=sev_pred.severity,
        severity_uncertainty=sev_pred.uncertainty,
        overall_confidence=reconciled.overall_confidence,
        model_version=HYBRID_ENGINE_VERSION,
        prediction_mode=overall_mode,
        prediction_status=overall_status,
        requires_human_review=reconciled.requires_human_review,
        disagreement=reconciled.disagreement,
        explanation=" ".join(explanation_parts),
        image_prediction=vision_pred.to_dict(),
        text_prediction=text_pred.to_dict(),
        severity_prediction=sev_pred.to_dict(),
        predicted_at=timestamp,
        error_message=error_message,
    )
