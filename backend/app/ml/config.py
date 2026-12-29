"""Shared ML configuration, canonical categories, and reproducibility helpers."""

from pathlib import Path
import random

from app.core.config import BACKEND_DIR, get_settings

# Canonical order matching seeded issue_categories in PostgreSQL.
CIVIC_CATEGORIES: tuple[str, ...] = (
    "Pothole",
    "Garbage",
    "Broken Streetlight",
    "Water Leakage",
    "Damaged Road",
    "Drainage Problem",
    "Other",
)

SEVERITY_LEVELS: tuple[str, ...] = ("low", "medium", "high", "critical")

# Explicit versions for honest development baselines (never presented as trained models).
DEV_VISION_VERSION = "dev-vision-untrained-v0.1"
DEV_NLP_VERSION = "dev-nlp-keyword-baseline-v0.1"
DEV_SEVERITY_VERSION = "dev-severity-heuristic-v0.1"
HYBRID_ENGINE_VERSION = "hybrid-engine-v0.1"


def get_model_dir() -> Path:
    """Resolve ML_MODEL_DIR anchored under backend/ when relative."""
    raw = Path(get_settings().ML_MODEL_DIR)
    if not raw.is_absolute():
        return (Path(BACKEND_DIR) / raw).resolve()
    return raw.resolve()


def set_global_seed(seed: int = 42) -> None:
    """Set deterministic seeds for reproducible training runs."""
    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed)
    except ImportError:
        pass
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except ImportError:
        pass
