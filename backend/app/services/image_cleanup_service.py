"""Safe orphan-image cleanup utility (dry-run by default).

Usage (run from backend/ with .venv active):
    python -m app.services.image_cleanup_service --retention-hours 24            # dry run
    python -m app.services.image_cleanup_service --retention-hours 24 --execute  # delete
"""

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import configure_logging, get_logger
from app.database.session import get_session_factory
from app.models.civic_issue import CivicIssue
from app.models.uploaded_image import UploadedImage
from app.services.storage_service import LocalImageStorage, _SAFE_FILENAME_RE

_logger = get_logger("image_cleanup")
_IMAGE_URL_PREFIX = "/api/v1/uploads/images/"


@dataclass(frozen=True)
class CleanupReport:
    """Privacy-safe summary of an orphan image cleanup scan or execution."""

    dry_run: bool
    retention_hours: int
    candidates_found: int
    deleted_db_records: int
    deleted_files: int
    missing_files: int
    skipped_unsafe_paths: int

    def to_dict(self) -> dict[str, int | bool]:
        return {
            "dry_run": self.dry_run,
            "retention_hours": self.retention_hours,
            "candidates_found": self.candidates_found,
            "deleted_db_records": self.deleted_db_records,
            "deleted_files": self.deleted_files,
            "missing_files": self.missing_files,
            "skipped_unsafe_paths": self.skipped_unsafe_paths,
        }


def cleanup_orphan_images(
    db: Session,
    *,
    storage: LocalImageStorage | None = None,
    retention_hours: int = 24,
    dry_run: bool = True,
) -> CleanupReport:
    """Find (and optionally remove) uploaded images unreferenced by any complaint.

    Always verifies references in `civic_issues.image_url`, restricts file deletions
    to validated UUID basenames strictly inside `storage.base_dir`, handles missing
    files safely, and never logs filenames or user identifiers.
    """
    if retention_hours < 1:
        raise ValueError("retention_hours must be at least 1.")

    active_storage = storage if storage is not None else LocalImageStorage()
    base_dir: Path = active_storage.base_dir
    cutoff = datetime.now(timezone.utc) - timedelta(hours=retention_hours)

    # Collect referenced filenames from civic_issues.image_url.
    referenced_urls = db.scalars(
        select(CivicIssue.image_url).where(CivicIssue.image_url.is_not(None))
    ).all()
    referenced_filenames: set[str] = set()
    for url in referenced_urls:
        if isinstance(url, str) and url.startswith(_IMAGE_URL_PREFIX):
            name = url[len(_IMAGE_URL_PREFIX):].strip()
            if name:
                referenced_filenames.add(name)

    old_records = db.scalars(
        select(UploadedImage).where(UploadedImage.created_at <= cutoff)
    ).all()

    orphans = [rec for rec in old_records if rec.filename not in referenced_filenames]

    deleted_db = 0
    deleted_files = 0
    missing_files = 0
    skipped_unsafe = 0

    for rec in orphans:
        if not _SAFE_FILENAME_RE.match(rec.filename):
            skipped_unsafe += 1
            continue

        target = (base_dir / rec.filename).resolve()
        if target.parent != base_dir:
            skipped_unsafe += 1
            continue

        if dry_run:
            if not target.is_file():
                missing_files += 1
            continue

        if target.is_file():
            target.unlink(missing_ok=True)
            deleted_files += 1
        else:
            missing_files += 1

        db.delete(rec)
        deleted_db += 1

    if not dry_run and deleted_db > 0:
        db.commit()

    report = CleanupReport(
        dry_run=dry_run,
        retention_hours=retention_hours,
        candidates_found=len(orphans),
        deleted_db_records=deleted_db,
        deleted_files=deleted_files,
        missing_files=missing_files,
        skipped_unsafe_paths=skipped_unsafe,
    )
    _logger.info(
        "Orphan image cleanup summary: dry_run=%s candidates=%d deleted_db=%d deleted_files=%d missing=%d skipped=%d",
        report.dry_run,
        report.candidates_found,
        report.deleted_db_records,
        report.deleted_files,
        report.missing_files,
        report.skipped_unsafe_paths,
        extra={"event": "image_cleanup"},
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Safe orphan image cleanup (dry-run by default).")
    parser.add_argument("--retention-hours", type=int, default=24)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually delete unreferenced files and DB rows (omit for dry run).",
    )
    args = parser.parse_args()
    configure_logging()

    session_factory = get_session_factory()
    with session_factory() as db:
        report = cleanup_orphan_images(
            db,
            retention_hours=args.retention_hours,
            dry_run=not args.execute,
        )
    print(json.dumps(report.to_dict(), indent=2))


if __name__ == "__main__":
    main()
