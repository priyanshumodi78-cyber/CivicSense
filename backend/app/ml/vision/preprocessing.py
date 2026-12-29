"""Image validation, quality checks, and PyTorch tensor preprocessing."""

from dataclasses import dataclass
from io import BytesIO
from typing import Any

from PIL import Image, ImageStat, UnidentifiedImageError

from app.core.config import get_settings

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
DEFAULT_IMAGE_SIZE = 224


class ImageValidationError(ValueError):
    """Raised when an image is unreadable, unsupported, corrupted, or fails dimension rules."""


@dataclass(frozen=True)
class ImageQualityReport:
    """Basic objective image metadata extracted during preprocessing."""

    format: str
    width: int
    height: int
    mode: str
    mean_brightness: float
    is_low_light: bool
    is_overexposed: bool
    is_low_contrast: bool
    warnings: tuple[str, ...]


def load_and_validate_image(data: bytes) -> tuple[Image.Image, ImageQualityReport]:
    """Validate image integrity, format, dimensions, and basic quality metrics."""
    if not data:
        raise ImageValidationError("Image data is empty.")

    settings = get_settings()
    try:
        with Image.open(BytesIO(data)) as raw_img:
            img_format = (raw_img.format or "").upper()
            if img_format not in ALLOWED_FORMATS:
                raise ImageValidationError(
                    f"Unsupported image format '{img_format or 'unknown'}'. Allowed: JPEG, PNG, WebP."
                )
            raw_img.verify()

        # Re-open after verify() because Pillow closes/invalidates the stream pointer.
        img = Image.open(BytesIO(data))
        rgb = img.convert("RGB")
        rgb.load()
    except ImageValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ImageValidationError("Corrupted or unreadable image file.") from exc

    width, height = rgb.size
    if width < settings.ML_MIN_IMAGE_DIM or height < settings.ML_MIN_IMAGE_DIM:
        raise ImageValidationError(
            f"Image dimensions ({width}x{height}) are below the minimum {settings.ML_MIN_IMAGE_DIM}px."
        )
    if width > settings.ML_MAX_IMAGE_DIM or height > settings.ML_MAX_IMAGE_DIM:
        raise ImageValidationError(
            f"Image dimensions ({width}x{height}) exceed the maximum {settings.ML_MAX_IMAGE_DIM}px."
        )

    gray = rgb.convert("L")
    stat = ImageStat.Stat(gray)
    mean_brightness = float(stat.mean[0])
    stddev = float(stat.stddev[0])

    warnings: list[str] = []
    is_low_light = mean_brightness < 35.0
    is_overexposed = mean_brightness > 235.0
    is_low_contrast = stddev < 12.0
    if is_low_light:
        warnings.append("Image appears very dark / low-light.")
    if is_overexposed:
        warnings.append("Image appears overexposed.")
    if is_low_contrast:
        warnings.append("Image has very low contrast or minimal visual detail.")

    report = ImageQualityReport(
        format=img_format,
        width=width,
        height=height,
        mode="RGB",
        mean_brightness=round(mean_brightness, 2),
        is_low_light=is_low_light,
        is_overexposed=is_overexposed,
        is_low_contrast=is_low_contrast,
        warnings=tuple(warnings),
    )
    return rgb, report


def preprocess_for_inference(image: Image.Image, image_size: int = DEFAULT_IMAGE_SIZE) -> Any:
    """Convert a validated RGB PIL image into a normalized (1, 3, H, W) PyTorch tensor."""
    from torchvision import transforms

    pipeline = transforms.Compose(
        [
            transforms.Resize((image_size, image_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )
    return pipeline(image).unsqueeze(0)


def get_training_transforms(image_size: int = DEFAULT_IMAGE_SIZE) -> tuple[Any, Any]:
    """Return train (with mild augmentations) and validation/test torchvision transforms."""
    from torchvision import transforms

    train_tf = transforms.Compose(
        [
            transforms.RandomResizedCrop(image_size, scale=(0.8, 1.0)),
            transforms.RandomHorizontalFlip(),
            transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.15),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )
    eval_tf = transforms.Compose(
        [
            transforms.Resize((image_size, image_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )
    return train_tf, eval_tf
