"""Modular image storage service with strict magic-byte validation and safe naming."""

from pathlib import Path
import re
from typing import Protocol
from uuid import uuid4

from app.core.config import BACKEND_DIR, get_settings
from app.core.exceptions import BadRequestError, NotFoundError

# Canonical magic-byte signatures mapped to (media_type, extension).
_SAFE_IMAGE_SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
)
_SAFE_FILENAME_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp)$")
_EXT_TO_MEDIA_TYPE = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


class ImageStorageBackend(Protocol):
    """Abstract storage interface allowing cloud object storage swap in later phases."""

    def save(self, *, data: bytes, extension: str, media_type: str) -> str: ...

    def resolve_path(self, filename: str) -> tuple[Path, str]: ...


def detect_image_type(data: bytes) -> tuple[str, str]:
    """Inspect magic bytes to detect allowed image formats (JPEG, PNG, WebP)."""
    for signature, media_type, ext in _SAFE_IMAGE_SIGNATURES:
        if data.startswith(signature):
            return media_type, ext

    # WebP container: RIFF????WEBP
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", ".webp"

    raise BadRequestError(
        "Unsupported or invalid image file. Upload a valid JPEG, PNG, or WebP image."
    )


class LocalImageStorage:
    """Development filesystem storage anchored inside configured UPLOAD_DIR."""

    def __init__(self, base_dir: Path | None = None) -> None:
        settings = get_settings()
        raw_dir = base_dir if base_dir is not None else Path(settings.UPLOAD_DIR)
        if not raw_dir.is_absolute():
            raw_dir = (Path(BACKEND_DIR) / raw_dir).resolve()
        else:
            raw_dir = raw_dir.resolve()
        self._base_dir = raw_dir
        self._base_dir.mkdir(parents=True, exist_ok=True)

    @property
    def base_dir(self) -> Path:
        return self._base_dir

    def save(self, *, data: bytes, extension: str, media_type: str) -> str:
        _ = media_type
        if extension not in _EXT_TO_MEDIA_TYPE:
            raise BadRequestError("Unsupported image extension.")
        filename = f"{uuid4().hex}{extension}"
        target = (self._base_dir / filename).resolve()
        if target.parent != self._base_dir:
            raise BadRequestError("Invalid upload path.")
        target.write_bytes(data)
        return filename

    def resolve_path(self, filename: str) -> tuple[Path, str]:
        if not _SAFE_FILENAME_RE.match(filename):
            raise NotFoundError("Image not found.")
        target = (self._base_dir / filename).resolve()
        if target.parent != self._base_dir or not target.is_file():
            raise NotFoundError("Image not found.")
        media_type = _EXT_TO_MEDIA_TYPE[target.suffix.lower()]
        return target, media_type


def get_image_storage() -> LocalImageStorage:
    """Return configured image storage adapter."""
    return LocalImageStorage()


def validate_and_store_image(
    *,
    data: bytes,
    storage: ImageStorageBackend | None = None,
) -> tuple[str, str, int]:
    """Validate upload size & magic bytes, store safely, and return metadata.

    Returns (filename, media_type, size_bytes).
    """
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    if not data:
        raise BadRequestError("Uploaded image file is empty.")
    if len(data) > max_bytes:
        raise BadRequestError(
            f"Image file exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    media_type, extension = detect_image_type(data)
    if media_type not in settings.ALLOWED_IMAGE_TYPES:
        raise BadRequestError(f"Image type '{media_type}' is not allowed.")

    backend = storage if storage is not None else get_image_storage()
    filename = backend.save(data=data, extension=extension, media_type=media_type)
    return filename, media_type, len(data)
