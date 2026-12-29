"""Validated PyTorch dataset loader expecting separate train/val/test class folders."""

from pathlib import Path
from typing import Any

from torchvision.datasets import ImageFolder

from app.ml.config import CIVIC_CATEGORIES


def validate_dataset_layout(root_dir: Path, *, expected_classes: tuple[str, ...] = CIVIC_CATEGORIES) -> dict[str, dict[str, int]]:
    """Validate that `train/`, `val/`, and `test/` splits exist with valid class folders."""
    summary: dict[str, dict[str, int]] = {}
    for split in ("train", "val", "test"):
        split_dir = root_dir / split
        if not split_dir.is_dir():
            raise FileNotFoundError(
                f"Missing '{split}' directory at {split_dir}. "
                "Create train/, val/, and test/ folders with class subdirectories."
            )
        counts: dict[str, int] = {}
        for entry in sorted(split_dir.iterdir()):
            if not entry.is_dir():
                continue
            if entry.name not in expected_classes:
                raise ValueError(
                    f"Unexpected class directory '{entry.name}' in {split}. "
                    f"Expected subset of: {expected_classes}"
                )
            num_images = sum(
                1
                for f in entry.iterdir()
                if f.is_file() and f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
            )
            counts[entry.name] = num_images
        if not counts or sum(counts.values()) == 0:
            raise ValueError(f"Split '{split}' contains no valid image files.")
        summary[split] = counts
    return summary


def load_image_split(split_dir: Path, transform: Any) -> ImageFolder:
    """Load a validated directory split using torchvision ImageFolder."""
    return ImageFolder(root=str(split_dir), transform=transform)
