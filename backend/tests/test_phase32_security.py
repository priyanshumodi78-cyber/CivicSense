"""Phase 3.2 regression tests: official personal complaints, image privacy, rate limits, and idempotency."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import hash_password
from app.models import (
    CivicIssue,
    IdempotencyKey,
    IssueCategory,
    IssueStatus,
    IssueStatusHistory,
    User,
    UserRole,
)
from tests.conftest import login_and_get_headers

VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _create_user(
    db_session: Session,
    *,
    email: str,
    password: str,
    role: UserRole,
    full_name: str,
    official_verified: bool = False,
) -> User:
    user = User(
        full_name=full_name,
        email=email,
        hashed_password=hash_password(password),
        role=role,
        is_active=True,
        is_verified=True,
        official_verified=official_verified,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _make_rect(min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> dict:
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [min_lon, min_lat],
                [max_lon, min_lat],
                [max_lon, max_lat],
                [min_lon, max_lat],
                [min_lon, min_lat],
            ]
        ],
    }


def test_official_personal_complaints_isolation_and_internal_note_privacy(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    sa = _create_user(
        db_session,
        email="sa.p32@example.com",
        password="SuperPass123",
        role=UserRole.SUPER_ADMIN,
        full_name="SA P32",
        official_verified=True,
    )
    off_a = _create_user(
        db_session,
        email="off.a.p32@example.com",
        password="OfficialPass123",
        role=UserRole.GOVERNMENT_OFFICIAL,
        full_name="Official A",
        official_verified=True,
    )
    off_b = _create_user(
        db_session,
        email="off.b.p32@example.com",
        password="OfficialPass123",
        role=UserRole.GOVERNMENT_OFFICIAL,
        full_name="Official B",
        official_verified=True,
    )

    sa_h, _ = login_and_get_headers(client, email=sa.email, password="SuperPass123")
    cit_h, _ = login_and_get_headers(client, email=citizen_user.email, password="CitizenPass123")
    off_a_h, _ = login_and_get_headers(client, email=off_a.email, password="OfficialPass123")
    off_b_h, _ = login_and_get_headers(client, email=off_b.email, password="OfficialPass123")

    cat_id = seeded_categories["Pothole"].id

    # Citizen creates a personal complaint.
    cit_issue = client.post(
        "/api/v1/issues/",
        headers=cit_h,
        json={
            "category_id": cat_id,
            "title": "Citizen personal pothole",
            "description": "Owned strictly by citizen.",
            "latitude": 12.9,
            "longitude": 77.5,
        },
    ).json()

    # Official A submits a personal complaint (outside any duty jurisdiction).
    off_a_issue_resp = client.post(
        "/api/v1/issues/",
        headers=off_a_h,
        json={
            "category_id": cat_id,
            "title": "Official A home street pothole",
            "description": "Personal civic complaint filed by an official.",
            "latitude": 12.95,
            "longitude": 77.6,
        },
    )
    assert off_a_issue_resp.status_code == 201, off_a_issue_resp.text
    off_a_issue_id = off_a_issue_resp.json()["id"]

    # Official A sees their personal complaint in /issues/my, NOT in /government/assignments.
    my_list = client.get("/api/v1/issues/my", headers=off_a_h)
    assert my_list.status_code == 200
    assert [i["id"] for i in my_list.json()["items"]] == [off_a_issue_id]
    assert client.get("/api/v1/government/assignments", headers=off_a_h).json()["total"] == 0

    # Isolation: Official A cannot access citizen's complaint; Official B cannot access Official A's.
    assert client.get(f"/api/v1/issues/{cit_issue['id']}", headers=off_a_h).status_code == 403
    assert client.get(f"/api/v1/issues/{off_a_issue_id}", headers=off_b_h).status_code == 403

    # Official A can edit metadata while reported, but CANNOT change status or add internal note.
    edit_meta = client.patch(
        f"/api/v1/issues/{off_a_issue_id}",
        headers=off_a_h,
        json={"title": "Updated personal complaint title"},
    )
    assert edit_meta.status_code == 200
    assert (
        client.patch(
            f"/api/v1/issues/{off_a_issue_id}",
            headers=off_a_h,
            json={"status": "resolved"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/issues/{off_a_issue_id}",
            headers=off_a_h,
            json={"remarks": "Sneaky internal note", "is_internal": True},
        ).status_code
        == 403
    )

    # Platform admin adds an internal note on Official A's personal complaint -> hidden from Official A!
    sa_upd = client.patch(
        f"/api/v1/issues/{off_a_issue_id}",
        headers=sa_h,
        json={"status": "verified", "remarks": "Confidential admin review", "is_internal": True},
    )
    assert sa_upd.status_code == 200
    assert any(h["is_internal"] for h in sa_upd.json()["status_history"])

    off_a_view = client.get(f"/api/v1/issues/{off_a_issue_id}", headers=off_a_h).json()
    assert all(not h["is_internal"] for h in off_a_view["status_history"])
    assert all("Confidential" not in (h["remarks"] or "") for h in off_a_view["status_history"])


def test_authenticated_image_privacy_and_scoping(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
    other_citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()

    sa = _create_user(
        db_session,
        email="sa.img@example.com",
        password="SuperPass123",
        role=UserRole.SUPER_ADMIN,
        full_name="SA IMG",
        official_verified=True,
    )
    off_auth = _create_user(
        db_session,
        email="off.auth@example.com",
        password="OfficialPass123",
        role=UserRole.GOVERNMENT_OFFICIAL,
        full_name="Authorized Official",
        official_verified=True,
    )
    off_other = _create_user(
        db_session,
        email="off.other@example.com",
        password="OfficialPass123",
        role=UserRole.GOVERNMENT_OFFICIAL,
        full_name="Other Official",
        official_verified=True,
    )

    sa_h, _ = login_and_get_headers(client, email=sa.email, password="SuperPass123")
    cit_h, _ = login_and_get_headers(client, email=citizen_user.email, password="CitizenPass123")
    other_cit_h, _ = login_and_get_headers(
        client, email=other_citizen_user.email, password="OtherPass123"
    )
    off_auth_h, _ = login_and_get_headers(client, email=off_auth.email, password="OfficialPass123")
    off_other_h, _ = login_and_get_headers(client, email=off_other.email, password="OfficialPass123")

    # Configure Authority & active verified membership for off_auth.
    auth = client.post(
        "/api/v1/government/authorities",
        headers=sa_h,
        json={"name": "Image Auth", "authority_type": "municipality", "state": "State"},
    ).json()
    client.post(
        "/api/v1/government/officials",
        headers=sa_h,
        json={
            "user_id": off_auth.id if isinstance(off_auth.id, str) else str(off_auth.id),
            "authority_id": auth["id"],
            "designation": "Inspector",
            "is_verified": True,
        },
    )

    # Citizen uploads image and attaches it to an issue assigned to auth.
    upload = client.post(
        "/api/v1/uploads/images",
        headers=cit_h,
        files={"file": ("evidence.png", VALID_PNG_BYTES, "image/png")},
    )
    assert upload.status_code == 201, upload.text
    image_url = upload.json()["url"]

    issue = client.post(
        "/api/v1/issues/",
        headers=cit_h,
        json={
            "category_id": seeded_categories["Water Leakage"].id,
            "title": "Leak photo test",
            "description": "Private image linked to complaint.",
            "latitude": 12.9,
            "longitude": 77.6,
            "image_url": image_url,
        },
    ).json()
    client.post(
        "/api/v1/government/assignments",
        headers=sa_h,
        json={"issue_id": issue["id"], "authority_id": auth["id"]},
    )

    # Unauthenticated -> 401
    assert client.get(image_url).status_code == 401
    # Uploader / owner -> 200
    owner_get = client.get(image_url, headers=cit_h)
    assert owner_get.status_code == 200
    assert "private" in owner_get.headers.get("cache-control", "")
    assert owner_get.headers.get("x-content-type-options") == "nosniff"
    # Authorized official -> 200
    assert client.get(image_url, headers=off_auth_h).status_code == 200
    # Platform admin -> 200
    assert client.get(image_url, headers=sa_h).status_code == 200
    # Unrelated citizen -> 403
    assert client.get(image_url, headers=other_cit_h).status_code == 403
    # Unrelated official -> 403
    assert client.get(image_url, headers=off_other_h).status_code == 403


def test_rate_limiting_and_trusted_proxy_protection(
    client: TestClient,
    citizen_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_LOGIN_MAX", "2")
    monkeypatch.setenv("RATE_LIMIT_LOGIN_WINDOW_SECONDS", "60")
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "[]")
    get_settings.cache_clear()
    rate_limiter.reset()

    for _ in range(2):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": citizen_user.email, "password": "WrongPassword1"},
            headers={"X-Forwarded-For": "203.0.113.10"},
        )
        assert r.status_code == 401

    # Changing X-Forwarded-For from untrusted peer MUST NOT bypass rate limit!
    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": citizen_user.email, "password": "WrongPassword1"},
        headers={"X-Forwarded-For": "203.0.113.99"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert "retry-after" in blocked.headers


def test_idempotency_replay_conflict_expiration_and_concurrency(
    client: TestClient,
    db_session: Session,
    test_engine,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )
    payload = {
        "category_id": seeded_categories["Drainage Problem"].id,
        "title": "Blocked storm drain",
        "description": "Waterlogging after heavy rain.",
        "latitude": 12.97,
        "longitude": 77.59,
    }

    # 1. First request creates issue.
    first = client.post(
        "/api/v1/issues/",
        headers={**headers, "Idempotency-Key": "key-alpha-001"},
        json=payload,
    )
    assert first.status_code == 201, first.text
    first_id = first.json()["id"]

    # 2. Same key + same payload replays original response without creating duplicate.
    replay = client.post(
        "/api/v1/issues/",
        headers={**headers, "Idempotency-Key": "key-alpha-001"},
        json=payload,
    )
    assert replay.status_code == 201
    assert replay.headers.get("x-idempotent-replay") == "true"
    assert replay.json()["id"] == first_id

    # 3. Same key + different payload -> 409 Conflict.
    conflict = client.post(
        "/api/v1/issues/",
        headers={**headers, "Idempotency-Key": "key-alpha-001"},
        json={**payload, "title": "Different title"},
    )
    assert conflict.status_code == 409

    # 4. Different key -> creates separate issue.
    second = client.post(
        "/api/v1/issues/",
        headers={**headers, "Idempotency-Key": "key-alpha-002"},
        json=payload,
    )
    assert second.status_code == 201
    assert second.json()["id"] != first_id

    # 5. Expired key allows reuse cleanly.
    rec = db_session.scalar(
        select(IdempotencyKey).where(IdempotencyKey.key == "key-alpha-001")
    )
    assert rec is not None
    rec.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.commit()

    after_expiry = client.post(
        "/api/v1/issues/",
        headers={**headers, "Idempotency-Key": "key-alpha-001"},
        json=payload,
    )
    assert after_expiry.status_code == 201
    assert after_expiry.json()["id"] != first_id

    # 6. Concurrent requests with same key via independent DB sessions create exactly 1 issue.
    citizen_id = citizen_user.id
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def submit_concurrent(_: int):
        from app.api.v1.endpoints import issues as issues_endpoint
        from app.schemas.issue import IssueCreateRequest
        from fastapi import BackgroundTasks, Response

        with SessionLocal() as sess:
            user = sess.get(User, citizen_id)
            assert user is not None
            return issues_endpoint.create_issue(
                payload=IssueCreateRequest(**{**payload, "title": "Concurrent drain issue"}),
                response=Response(),
                background_tasks=BackgroundTasks(),
                idempotency_key="key-concurrent-001",
                current_user=user,
                db=sess,
            )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(submit_concurrent, range(4)))

    unique_ids = {r.id for r in results}
    assert len(unique_ids) == 1
    count = db_session.scalar(
        select(func.count(CivicIssue.id)).where(CivicIssue.title == "Concurrent drain issue")
    )
    assert count == 1
