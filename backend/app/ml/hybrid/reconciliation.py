"""Explicit category reconciliation between Vision and NLP predictions."""

from dataclasses import dataclass

from app.ml.nlp.predict import TextPrediction
from app.ml.vision.predict import VisionPrediction

# When both trained models are active, weight vision slightly higher for physical damage.
VISION_WEIGHT = 0.55
TEXT_WEIGHT = 0.45


@dataclass(frozen=True)
class ReconciliationResult:
    predicted_category: str | None
    overall_confidence: float | None
    disagreement: bool
    requires_human_review: bool
    summary: str


def reconcile_predictions(
    *,
    vision_pred: VisionPrediction,
    text_pred: TextPrediction,
    review_confidence_threshold: float = 0.85,
) -> ReconciliationResult:
    """Reconcile Vision and NLP outputs transparently with disagreement detection."""
    v_ok = vision_pred.status == "completed" and vision_pred.category is not None
    t_ok = text_pred.status == "completed" and text_pred.category is not None

    if not v_ok and not t_ok:
        return ReconciliationResult(
            predicted_category=None,
            overall_confidence=None,
            disagreement=False,
            requires_human_review=True,
            summary="Neither image nor text prediction produced a category; human review is required.",
        )

    if v_ok and not t_ok:
        conf = vision_pred.confidence
        needs_review = (
            vision_pred.mode != "trained"
            or conf is None
            or conf < review_confidence_threshold
        )
        return ReconciliationResult(
            predicted_category=vision_pred.category,
            overall_confidence=conf,
            disagreement=False,
            requires_human_review=needs_review,
            summary=f"Used image prediction '{vision_pred.category}' (text prediction unavailable).",
        )

    if t_ok and not v_ok:
        conf = text_pred.confidence
        needs_review = (
            text_pred.mode != "trained"
            or conf is None
            or conf < review_confidence_threshold
        )
        return ReconciliationResult(
            predicted_category=text_pred.category,
            overall_confidence=conf,
            disagreement=False,
            requires_human_review=needs_review,
            summary=(
                f"Used text prediction '{text_pred.category}' "
                f"({'image not provided' if vision_pred.status == 'skipped' else 'image classifier unavailable'})."
            ),
        )

    # Both modalities produced a category.
    v_conf = float(vision_pred.confidence or 0.0)
    t_conf = float(text_pred.confidence or 0.0)
    if vision_pred.category == text_pred.category:
        combined = round(min(1.0, VISION_WEIGHT * v_conf + TEXT_WEIGHT * t_conf), 4)
        both_trained = vision_pred.mode == "trained" and text_pred.mode == "trained"
        return ReconciliationResult(
            predicted_category=vision_pred.category,
            overall_confidence=combined,
            disagreement=False,
            requires_human_review=(not both_trained) or combined < review_confidence_threshold,
            summary=f"Image and text models agreed on '{vision_pred.category}'.",
        )

    # Disagreement: choose higher weighted score and ALWAYS require human review.
    v_weighted = VISION_WEIGHT * v_conf
    t_weighted = TEXT_WEIGHT * t_conf
    if v_weighted >= t_weighted:
        chosen = vision_pred.category
        chosen_conf = round(v_weighted, 4)
    else:
        chosen = text_pred.category
        chosen_conf = round(t_weighted, 4)

    return ReconciliationResult(
        predicted_category=chosen,
        overall_confidence=chosen_conf,
        disagreement=True,
        requires_human_review=True,
        summary=(
            f"Disagreement: image suggested '{vision_pred.category}' ({v_conf:.2f}) "
            f"while text suggested '{text_pred.category}' ({t_conf:.2f}). "
            f"Provisionally leaning '{chosen}' — human verification required."
        ),
    )
