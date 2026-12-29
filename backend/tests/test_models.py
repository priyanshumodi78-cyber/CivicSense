"""Database model, constraint, seed data, and PostGIS index tests."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from geoalchemy2 import Geography
from sqlalchemy import cast, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, hash_refresh_token
from app.models import (
    CivicIssue,
    IssueCategory,
    IssueSeverity,
    IssueStatus,
    IssueStatusHistory,
    RefreshToken,
    User,
    UserRole,
)


def _point(lon: float, lat: float):
    return cast(
        func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326),
        Geography(geometry_type="POINT", srid=4326),
    )


def test_seeded_categories_match_phase2_spec(seeded_categories: dict[str, IssueCategory]) -> None:
    expected = {
        "Pothole",
        "Garbage",
        "Broken Streetlight",
        "Water Leakage",
        "Damaged Road",
        "Drainage Problem",
        "Other",
    }
    assert set(seeded_categories.keys()) == expected
    assert all(isinstance(cat.id, int) for cat in seeded_categories.values())


def test_postgis_gist_index_exists(db_session: Session) -> None:
    indexes = db_session.execute(
        text(
            "SELECT indexname, indexdef FROM pg_indexes "
            "WHERE tablename = 'civic_issues' AND indexdef ILIKE '%gist%'"
        )
    ).all()
    assert any(row[0] == "idx_civic_issues_location_gist" for row in indexes)


def test_model_creation_and_relationships(
    db_session: Session,
    citizen_user: User,
    admin_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    category = seeded_categories["Pothole"]
    issue = CivicIssue(
        citizen_id=citizen_user.id,
        category_id=category.id,
        title="Deep pothole near bus stop",
        description="Large pothole causing traffic slowdown near the main junction.",
        location=_point(77.5946, 12.9716),
        address="MG Road, Bengaluru",
        severity=IssueSeverity.HIGH,
        status=IssueStatus.REPORTED,
    )
    db_session.add(issue)
    db_session.flush()

    history = IssueStatusHistory(
        issue_id=issue.id,
        old_status=None,
        new_status=IssueStatus.REPORTED,
        changed_by=citizen_user.id,
        remarks="Initial report.",
    )
    token = RefreshToken(
        user_id=admin_user.id,
        token_hash=hash_refresh_token("opaque-test-token"),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db_session.add_all([history, token])
    db_session.commit()
    db_session.refresh(issue)

    assert isinstance(issue.id, UUID)
    assert issue.citizen.id == citizen_user.id
    assert issue.category.name == "Pothole"
    assert len(issue.status_history) == 1
    assert issue.status_history[0].changed_by_user.id == citizen_user.id


def test_user_email_unique_and_lowercase_constraints(db_session: Session, citizen_user: User) -> None:
    dup = User(
        full_name="Duplicate",
        email=citizen_user.email,
        hashed_password=hash_password("AnotherPass123"),
        role=UserRole.CITIZEN,
    )
    db_session.add(dup)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    upper = User(
        full_name="Uppercase Email",
        email="UPPER@EXAMPLE.COM",
        hashed_password=hash_password("AnotherPass123"),
        role=UserRole.CITIZEN,
    )
    db_session.add(upper)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_issue_check_constraints(
    db_session: Session,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    category = seeded_categories["Garbage"]

    bad_confidence = CivicIssue(
        citizen_id=citizen_user.id,
        category_id=category.id,
        title="Bad confidence",
        description="Confidence above 1 should fail.",
        location=_point(77.59, 12.97),
        ai_confidence=Decimal("1.5000"),
    )
    db_session.add(bad_confidence)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    resolved_without_ts = CivicIssue(
        citizen_id=citizen_user.id,
        category_id=category.id,
        title="Resolved missing timestamp",
        description="Resolved status requires resolved_at timestamp.",
        location=_point(77.59, 12.97),
        status=IssueStatus.RESOLVED,
        resolved_at=None,
    )
    db_session.add(resolved_without_ts)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_refresh_token_hash_must_be_unique(db_session: Session, citizen_user: User) -> None:
    digest = hash_refresh_token("shared-raw-value")
    expires = datetime.now(timezone.utc) + timedelta(days=7)
    db_session.add(RefreshToken(user_id=citizen_user.id, token_hash=digest, expires_at=expires))
    db_session.commit()

    db_session.add(RefreshToken(user_id=citizen_user.id, token_hash=digest, expires_at=expires))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_status_history_rejects_noop_transition(
    db_session: Session,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    issue = CivicIssue(
        citizen_id=citizen_user.id,
        category_id=seeded_categories["Other"].id,
        title="Noop history check",
        description="old_status and new_status must differ.",
        location=_point(77.59, 12.97),
    )
    db_session.add(issue)
    db_session.flush()

    db_session.add(
        IssueStatusHistory(
            issue_id=issue.id,
            old_status=IssueStatus.REPORTED,
            new_status=IssueStatus.REPORTED,
            changed_by=citizen_user.id,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
