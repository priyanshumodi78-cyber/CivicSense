"""Provisional severity estimation module (never auto-rejects or deprioritizes)."""

from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings
from app.ml.config import DEV_SEVERITY_VERSION
from app.ml.nlp.predict import TextPrediction
from app.ml.severity.features import CATEGORY_RISK_PRIORS, extract_severity_features
from app.ml.vision.predict import VisionPrediction

_INDEX_TO_SEVERITY = {0: "low", 1: "medium", 2: "high", 3: "critical"}


@dataclass(frozen=True)
class SeverityPrediction:
    status: str  # "completed" | "unavailable"
    mode: str  # "trained" | "development_baseline" | "unavailable"
    severity: str | None
    uncertainty: str  # "low" | "moderate" | "high"
    model_version: str = DEV_SEVERITY_VERSION
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "mode": self.mode,
            "severity": self.severity,
            "uncertainty": self.uncertainty,
            "model_version": self.model_version,
            "reasons": self.reasons,
        }


def estimate_severity(
    *,
    predicted_category: str | None,
    description_text: str | None,
    vision_pred: VisionPrediction,
    text_pred: TextPrediction,
    citizen_severity: str | None = None,
) -> SeverityPrediction:
    """Estimate provisional severity with explicit uncertainty & transparent rationale.

    Never relies on image confidence alone and never invents missing measurements.
    """
    settings = get_settings()
    if not settings.ML_DEV_BASELINE_ENABLED and not settings.ML_SEVERITY_ARTIFACT:
        return SeverityPrediction(
            status="unavailable",
            mode="unavailable",
            severity=None,
            uncertainty="high",
            reasons=["Severity model artifact is not configured and dev baseline is disabled."],
        )

    features = extract_severity_features(
        predicted_category=predicted_category,
        description_text=description_text,
        vision_pred=vision_pred,
        text_pred=text_pred,
        citizen_severity=citizen_severity,
    )

    score = CATEGORY_RISK_PRIORS.get(predicted_category or "Other", 1)
    reasons: list[str] = [
        f"Base category risk prior for '{predicted_category or 'Other'}' (provisional heuristic)."
    ]

    if features.high_risk_terms:
        score = min(3, score + (2 if any(t in {"live wire", "electric shock", "collapse", "accident"} for t in features.high_risk_terms) else 1))
        reasons.append(f"Safety/urgency terms detected in text: {', '.join(features.high_risk_terms[:4])}.")
    elif features.description_word_count < 6:
        reasons.append("Short description provides limited context for severity estimation.")

    # Never downgrade citizen-reported critical/high silently — note discrepancy for reviewers.
    if citizen_severity in {"high", "critical"} and _INDEX_TO_SEVERITY[score] in {"low", "medium"}:
        reasons.append(
            f"Citizen estimated '{citizen_severity}'; keeping elevated attention for human review."
        )
        score = max(score, 2 if citizen_severity == "high" else 3)

    # Always report high/moderate uncertainty while provisional heuristic is active.
    if features.vision_available and features.text_available and features.models_agree:
        uncertainty = "moderate"
    else:
        uncertainty = "high"
        reasons.append(
            "Uncertainty is high because full dual-modality trained verification is unavailable."
        )

    return SeverityPrediction(
        status="completed",
        mode="development_baseline",
        severity=_INDEX_TO_SEVERITY[score],
        uncertainty=uncertainty,
        model_version=DEV_SEVERITY_VERSION,
        reasons=reasons,
    )
