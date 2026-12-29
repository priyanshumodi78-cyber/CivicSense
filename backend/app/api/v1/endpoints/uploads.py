"""Secure authenticated image upload and retrieval endpoints (/api/v1/uploads)."""

from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, has_department_scope, is_platform_admin
from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, NotFoundError
from app.core.rate_limit import rate_limit_by_user
from app.database.session import get_db
from app.models.civic_issue import CivicIssue
from app.models.enums import GOVERNMENT_ROLES
from app.models.uploaded_image import UploadedImage
from app.models.user import User
from app.services.storage_service import get_image_storage, validate_and_store_image

router = APIRouter(prefix="/uploads", tags=["Uploads"])


class ImageUploadResponse(BaseModel):
    """Returned after validating and storing an uploaded civic issue image."""

    filename: str
    url: str
    content_type: str
    size_bytes: int


_upload_rate_limit = rate_limit_by_user(
    scope="upload_image",
    max_requests_attr="RATE_LIMIT_UPLOAD_MAX",
    window_seconds_attr="RATE_LIMIT_UPLOAD_WINDOW_SECONDS",
    user_dependency=get_current_user,
)


def _can_view_image(
    db: Session,
    *,
    image_record: UploadedImage | None,
    image_url: str,
    user: User,
) -> bool:
    """Enforce ownership and authority/department scoping for stored images."""
    if is_platform_admin(user):
        return True
    if image_record is not None and image_record.uploader_id == user.id:
        return True

    # Check whether an accessible civic issue references this image.
    issues = db.scalars(
        select(CivicIssue).where(CivicIssue.image_url == image_url)
    ).all()
    for issue in issues:
        if issue.citizen_id == user.id:
            return True
        if (
            user.role in GOVERNMENT_ROLES
            and issue.authority_id is not None
            and has_department_scope(db, user, issue.authority_id, issue.department_id)
        ):
            return True

    return False


@router.post(
    "/images",
    response_model=ImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and validate a civic issue image",
    dependencies=[Depends(_upload_rate_limit)],
)
async def upload_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImageUploadResponse:
    """Validate file size and magic bytes, persist under a UUID filename, and record ownership."""
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    # Read up to max_bytes + 1 so oversized payloads are rejected without unbounded buffering.
    data = await file.read(max_bytes + 1)
    filename, media_type, size_bytes = validate_and_store_image(data=data)

    record = UploadedImage(
        filename=filename,
        uploader_id=current_user.id,
        content_type=media_type,
        size_bytes=size_bytes,
    )
    db.add(record)
    db.commit()

    return ImageUploadResponse(
        filename=filename,
        url=f"{settings.API_V1_PREFIX}/uploads/images/{filename}",
        content_type=media_type,
        size_bytes=size_bytes,
    )


@router.get(
    "/images/{filename}",
    summary="Retrieve an authorized uploaded civic issue image",
)
def get_image(
    filename: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Serve stored images only to the uploader, issue owner, or authorized government official."""
    settings = get_settings()
    storage = get_image_storage()
    # Validates strict UUID regex and prevents directory traversal before touching DB or FS.
    path, media_type = storage.resolve_path(filename)

    image_url = f"{settings.API_V1_PREFIX}/uploads/images/{filename}"
    image_record = db.scalar(
        select(UploadedImage).where(UploadedImage.filename == filename)
    )
    if not _can_view_image(
        db,
        image_record=image_record,
        image_url=image_url,
        user=current_user,
    ):
        raise AuthorizationError("You do not have permission to view this image.")

    if image_record is None and not is_platform_admin(current_user):
        raise NotFoundError("Image not found.")

    return FileResponse(
        path=path,
        media_type=media_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=300",
        },
    )
