"""NLP complaint text inference wrapper.

When no trained TF-IDF artifact is configured and ML_DEV_BASELINE_ENABLED=true,
runs a transparent keyword/phrase matching baseline explicitly labelled
`mode='development_baseline'` — NEVER represented as a trained NLP model.
"""

from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings
from app.ml.config import DEV_NLP_VERSION
from app.ml.nlp.preprocessing import clean_text
from app.ml.registry.model_registry import load_artifact_metadata, resolve_safe_artifact

# Transparent bilingual-extensible keyword/phrase table used ONLY in development_baseline mode.
_DEV_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Pothole": (
        "pothole",
        "potholes",
        "crater",
        "pit on road",
        "hole in road",
        "gadha",
        "गड्ढा",
    ),
    "Garbage": (
        "garbage",
        "trash",
        "waste",
        "rubbish",
        "litter",
        "dump",
        "uncollected",
        "kachra",
        "कचरा",
    ),
    "Broken Streetlight": (
        "streetlight",
        "street light",
        "lamp post",
        "light pole",
        "bulb",
        "dark road",
        "flickering light",
        "no light",
        "बत्ती",
    ),
    "Water Leakage": (
        "water leak",
        "water leakage",
        "leaking pipe",
        "burst pipe",
        "broken pipe",
        "water main",
        "pipeline leak",
        "seepage",
        "पानी रिसाव",
    ),
    "Damaged Road": (
        "damaged road",
        "broken road",
        "cracked road",
        "road damage",
        "eroded road",
        "washed out",
        "asphalt",
        "road collapse",
        "टूटी सड़क",
    ),
    "Drainage Problem": (
        "drain",
        "drainage",
        "sewer",
        "sewage",
        "manhole",
        "clogged",
        "blocked drain",
        "overflowing",
        "waterlogging",
        "नाली",
    ),
}

_CONTEXT_URGENCY_TERMS = (
    "accident",
    "injury",
    "injured",
    "school",
    "hospital",
    "collapse",
    "flood",
    "flooding",
    "electric shock",
    "sparking",
    "live wire",
    "emergency",
    "urgent",
    "danger",
    "dangerous",
    "traffic jam",
)


@dataclass(frozen=True)
class TextPrediction:
    """Output of the NLP complaint analysis component."""

    status: str  # "completed" | "skipped" | "unavailable" | "failed"
    mode: str  # "trained" | "development_baseline" | "unavailable"
    category: str | None = None
    confidence: float | None = None
    model_version: str = DEV_NLP_VERSION
    matched_terms: list[str] = field(default_factory=list)
    urgency_indicators: list[str] = field(default_factory=list)
    probabilities: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "mode": self.mode,
            "category": self.category,
            "confidence": self.confidence,
            "model_version": self.model_version,
            "matched_terms": self.matched_terms,
            "urgency_indicators": self.urgency_indicators,
            "probabilities": self.probabilities,
            "warnings": self.warnings,
            "error": self.error,
        }


_cached_pipeline: dict[str, tuple[Any, str]] = {}


def _load_trained_nlp() -> tuple[Any, str] | None:
    settings = get_settings()
    artifact_path = resolve_safe_artifact(settings.ML_NLP_ARTIFACT)
    if artifact_path is None:
        return None
    key = str(artifact_path)
    if key in _cached_pipeline:
        return _cached_pipeline[key]
    import joblib

    pipeline = joblib.load(artifact_path)
    meta = load_artifact_metadata(artifact_path)
    version = str(meta.get("model_version") or "custom-nlp")
    bundle: tuple[Any, str] = (pipeline, version)
    _cached_pipeline[key] = bundle
    return bundle


def _run_keyword_baseline(normalized_text: str) -> TextPrediction:
    hits_by_cat: dict[str, list[str]] = {}
    for category, terms in _DEV_KEYWORDS.items():
        matched = [term for term in terms if term in normalized_text]
        if matched:
            hits_by_cat[category] = matched

    urgency = [term for term in _CONTEXT_URGENCY_TERMS if term in normalized_text]

    if not hits_by_cat:
        return TextPrediction(
            status="completed",
            mode="development_baseline",
            category="Other",
            confidence=0.35,
            model_version=DEV_NLP_VERSION,
            matched_terms=[],
            urgency_indicators=urgency,
            warnings=[
                "Development baseline (keyword/phrase matcher, NOT a trained NLP model). "
                "No category keywords matched; defaulting suggestion to 'Other' with low confidence."
            ],
        )

    ranked = sorted(hits_by_cat.items(), key=lambda item: len(item[1]), reverse=True)
    best_cat, best_terms = ranked[0]
    total_hits = sum(len(v) for v in hits_by_cat.values())
    # Conservative heuristic confidence capped well below 1.0 (uncalibrated).
    raw_conf = 0.45 + 0.25 * (len(best_terms) / max(1, total_hits)) + min(0.10, 0.05 * (len(best_terms) - 1))
    confidence = round(min(0.80, raw_conf), 4)

    return TextPrediction(
        status="completed",
        mode="development_baseline",
        category=best_cat,
        confidence=confidence,
        model_version=DEV_NLP_VERSION,
        matched_terms=best_terms,
        urgency_indicators=urgency,
        warnings=[
            "Development baseline (keyword/phrase matcher, NOT a trained NLP model). "
            "Confidence is an uncalibrated heuristic score."
        ],
    )


def predict_text(title: str | None, description: str | None) -> TextPrediction:
    """Analyze complaint title + description using trained TF-IDF pipeline or dev baseline."""
    combined = f"{title or ''} {description or ''}".strip()
    cleaned = clean_text(combined)
    if cleaned.is_empty:
        return TextPrediction(
            status="skipped",
            mode="unavailable",
            model_version=DEV_NLP_VERSION,
            warnings=["Empty complaint text; NLP prediction skipped."],
        )

    settings = get_settings()
    artifact_path = resolve_safe_artifact(settings.ML_NLP_ARTIFACT)
    if artifact_path is not None:
        try:
            loaded = _load_trained_nlp()
            if loaded is None:
                return TextPrediction(
                    status="unavailable",
                    mode="development_baseline" if settings.ML_DEV_BASELINE_ENABLED else "unavailable",
                    model_version=DEV_NLP_VERSION,
                    warnings=["Configured NLP artifact could not be loaded safely."],
                )
            pipeline, version = loaded
            classes = [str(c) for c in pipeline.classes_]
            if hasattr(pipeline, "predict_proba"):
                probs = [float(p) for p in pipeline.predict_proba([cleaned.normalized])[0].tolist()]
                prob_map = {c: round(p, 4) for c, p in zip(classes, probs)}
                best_idx = max(range(len(probs)), key=lambda i: probs[i])
                pred_cat = classes[best_idx]
                conf = round(probs[best_idx], 4)
            else:
                pred_cat = str(pipeline.predict([cleaned.normalized])[0])
                prob_map = {}
                conf = 0.5
            urgency = [term for term in _CONTEXT_URGENCY_TERMS if term in cleaned.normalized]
            return TextPrediction(
                status="completed",
                mode="trained",
                category=pred_cat,
                confidence=conf,
                model_version=version,
                urgency_indicators=urgency,
                probabilities=prob_map,
            )
        except Exception as exc:
            return TextPrediction(
                status="failed",
                mode="trained",
                model_version=DEV_NLP_VERSION,
                error=f"NLP inference failed safely: {type(exc).__name__}.",
            )

    if not settings.ML_DEV_BASELINE_ENABLED:
        return TextPrediction(
            status="unavailable",
            mode="unavailable",
            model_version=DEV_NLP_VERSION,
            warnings=["No trained NLP model artifact configured and dev baseline is disabled."],
        )

    return _run_keyword_baseline(cleaned.normalized)
