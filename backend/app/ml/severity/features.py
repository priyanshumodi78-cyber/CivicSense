"""Feature extraction for severity estimation (never fabricates missing measurements)."""

from dataclasses import dataclass

from app.ml.nlp.predict import TextPrediction
from app.ml.vision.predict import VisionPrediction

# Domain priors reflect infrastructure/safety risk only as a provisional starting signal.
CATEGORY_RISK_PRIORS: dict[str, int] = {
    "Water Leakage": 2,
    "Drainage Problem": 2,
    "Damaged Road": 2,
    "Pothole": 2,
    "Broken Streetlight": 1,
    "Garbage": 1,
    "Other": 1,
}

HIGH_RISK_INDICATORS = (
    "accident",
    "injury",
    "injured",
    "school",
    "hospital",
    "collapse",
    "live wire",
    "electric shock",
    "sparking",
    "flood",
    "flooding",
    "emergency",
    "deep",
    "burst",
    "open manhole",
)


@dataclass(frozen=True)
class SeverityFeatures:
    predicted_category: str | None
    vision_available: bool
    text_available: bool
    models_agree: bool
    urgency_term_count: int
    high_risk_terms: tuple[str, ...]
    description_word_count: int
    citizen_severity: str | None


def extract_severity_features(
    *,
    predicted_category: str | None,
    description_text: str | None,
    vision_pred: VisionPrediction,
    text_pred: TextPrediction,
    citizen_severity: str | None = None,
) -> SeverityFeatures:
    lower = (description_text or "").lower()
    matched_risk = tuple(term for term in HIGH_RISK_INDICATORS if term in lower)
    word_count = len([w for w in lower.split() if w.strip()])
    vision_ok = vision_pred.category is not None
    text_ok = text_pred.category is not None
    agree = bool(vision_ok and text_ok and vision_pred.category == text_pred.category)

    return SeverityFeatures(
        predicted_category=predicted_category,
        vision_available=vision_ok,
        text_available=text_ok,
        models_agree=agree,
        urgency_term_count=len(set(text_pred.urgency_indicators) | set(matched_risk)),
        high_risk_terms=matched_risk,
        description_word_count=word_count,
        citizen_severity=citizen_severity,
    )
