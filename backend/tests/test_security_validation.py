"""Phase 3.1 security, authorization, upload, token, and validation regression tests."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import IssueCategory, User, UserRole
from tests.conftest import TEST_JWT_SECRET, login_and_get_headers

VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_unauthenticated_access_rejected_across_protected_apis(client: TestClient) -> None:
    fake_id = "00000000-0000-0000-0000-000000000001"
    checks = [
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/issues/"),
        ("GET", "/api/v1/issues/my"),
        ("GET", "/api/v1/issues/nearby?latitude=12.9&longitude=77.6&radius=1000"),
        ("GET", f"/api/v1/issues/{fake_id}"),
        ("PATCH", f"/api/v1/issues/{fake_id}"),
        ("GET", "/api/v1/government/authorities"),
        ("GET", "/api/v1/government/departments"),
        ("GET", "/api/v1/government/officials"),
        ("GET", "/api/v1/government/assignments"),
        ("GET", f"/api/v1/government/assignments/issue/{fake_id}/history"),
        ("GET", "/api/v1/notifications"),
        ("PATCH", "/api/v1/notifications/read-all"),
    ]
    for method, url in checks:
        resp = client.request(method, url)
        assert resp.status_code == 401, f"Expected 401 for {method} {url}, got {resp.status_code}"


def test_expired_and_tampered_jwt_rejected(client: TestClient, citizen_user: User) -> None:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {
            "sub": str(citizen_user.id),
            "role": citizen_user.role.value,
            "type": "access",
            "iat": now - timedelta(minutes=30),
            "exp": now - timedelta(minutes=5),
        },
        TEST_JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code
        == 401
    )

    tampered = jwt.encode(
        {
            "sub": str(citizen_user.id),
            "role": "super_admin",
            "type": "access",
            "iat": now,
            "exp": now + timedelta(minutes=15),
        },
        "wrong-signing-key-0123456789abcdef",
        algorithm=settings.JWT_ALGORITHM,
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code
        == 401
    )


def test_citizen_cannot_access_government_endpoints_or_assignment_history(
    client: TestClient,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    cit_headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )
    issue = client.post(
        "/api/v1/issues/",
        headers=cit_headers,
        json={
            "category_id": seeded_categories["Pothole"].id,
            "title": "Citizen test pothole",
            "description": "Created to test authorization boundaries.",
            "latitude": 12.97,
            "longitude": 77.59,
        },
    ).json()

    for url in [
        "/api/v1/government/authorities",
        "/api/v1/government/departments",
        "/api/v1/government/officials",
        "/api/v1/government/assignments",
        f"/api/v1/government/assignments/issue/{issue['id']}/history",
    ]:
        assert client.get(url, headers=cit_headers).status_code == 403, f"Expected 403 for {url}"


def test_image_url_rejects_unsafe_schemes(
    client: TestClient,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )
    cat_id = seeded_categories["Other"].id

    for bad_url in [
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://example.com/photo.jpg",
        "../../etc/passwd",
    ]:
        resp = client.post(
            "/api/v1/issues/",
            headers=headers,
            json={
                "category_id": cat_id,
                "title": "Unsafe URL test",
                "description": "Should fail URL scheme validation.",
                "latitude": 12.9,
                "longitude": 77.5,
                "image_url": bad_url,
            },
        )
        assert resp.status_code == 422, f"Expected 422 for {bad_url!r}, got {resp.status_code}"


def test_upload_edge_cases_and_no_path_leakage(
    client: TestClient,
    citizen_user: User,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )

    # Empty upload
    empty = client.post(
        "/api/v1/uploads/images",
        headers=headers,
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty.status_code == 400
    assert str(tmp_path) not in empty.text

    # Invalid extension with non-image content
    exe = client.post(
        "/api/v1/uploads/images",
        headers=headers,
        files={"file": ("malware.exe", b"MZ\x90\x00\x03\x00\x00\x00", "application/octet-stream")},
    )
    assert exe.status_code == 400
    assert str(tmp_path) not in exe.text

    # Valid PNG magic bytes with spoofed declared MIME -> server trusts magic bytes only
    spoofed_mime = client.post(
        "/api/v1/uploads/images",
        headers=headers,
        files={"file": ("weird.txt", VALID_PNG_BYTES, "text/plain")},
    )
    assert spoofed_mime.status_code == 201
    body = spoofed_mime.json()
    assert body["content_type"] == "image/png"
    assert body["filename"].endswith(".png")
    assert str(tmp_path) not in spoofed_mime.text


def test_coordinate_boundaries_and_blank_fields(
    client: TestClient,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )
    cat_id = seeded_categories["Damaged Road"].id

    # Valid extreme boundaries
    for lat, lon in [(-90.0, -180.0), (90.0, 180.0), (0.0, 0.0)]:
        ok = client.post(
            "/api/v1/issues/",
            headers=headers,
            json={
                "category_id": cat_id,
                "title": "Boundary test",
                "description": "Coordinate boundary validation check.",
                "latitude": lat,
                "longitude": lon,
            },
        )
        assert ok.status_code == 201, ok.text

    # Invalid coordinates & missing coords & blank title/description
    bad_payloads = [
        {"category_id": cat_id, "title": "Bad", "description": "Valid desc", "latitude": -90.01, "longitude": 0.0},
        {"category_id": cat_id, "title": "Bad", "description": "Valid desc", "latitude": 0.0, "longitude": 180.01},
        {"category_id": cat_id, "title": "Missing", "description": "Valid desc"},
        {"category_id": cat_id, "title": "   ", "description": "Valid desc", "latitude": 12.9, "longitude": 77.5},
        {"category_id": cat_id, "title": "Valid", "description": "   ", "latitude": 12.9, "longitude": 77.5},
    ]
    for payload in bad_payloads:
        resp = client.post("/api/v1/issues/", headers=headers, json=payload)
        assert resp.status_code == 422, f"Expected 422 for {payload}, got {resp.status_code}"


def test_cross_authority_assignment_history_denied(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    sa = User(
        full_name="SA",
        email="sa.sec@example.com",
        hashed_password=hash_password("SuperPass123"),
        role=UserRole.SUPER_ADMIN,
        is_active=True,
        is_verified=True,
        official_verified=True,
    )
    off_other = User(
        full_name="Other Official",
        email="other.off@example.com",
        hashed_password=hash_password("OfficialPass123"),
        role=UserRole.GOVERNMENT_OFFICIAL,
        is_active=True,
        is_verified=True,
        official_verified=True,
    )
    db_session.add_all([sa, off_other])
    db_session.commit()

    sa_h, _ = login_and_get_headers(client, email=sa.email, password="SuperPass123")
    cit_h, _ = login_and_get_headers(client, email=citizen_user.email, password="CitizenPass123")
    off_h, _ = login_and_get_headers(client, email=off_other.email, password="OfficialPass123")

    auth = client.post(
        "/api/v1/government/authorities",
        headers=sa_h,
        json={"name": "Secure Auth", "authority_type": "municipality", "state": "S1"},
    ).json()
    issue = client.post(
        "/api/v1/issues/",
        headers=cit_h,
        json={
            "category_id": seeded_categories["Garbage"].id,
            "title": "Scoped issue",
            "description": "Only assigned authority officials may inspect.",
            "latitude": 12.9,
            "longitude": 77.6,
        },
    ).json()
    client.post(
        "/api/v1/government/assignments",
        headers=sa_h,
        json={"issue_id": issue["id"], "authority_id": auth["id"]},
    )

    assert (
        client.get(
            f"/api/v1/government/assignments/issue/{issue['id']}/history",
            headers=off_h,
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/government/assignments/issue/{issue['id']}/history",
            headers=sa_h,
        ).status_code
        == 200
    )
