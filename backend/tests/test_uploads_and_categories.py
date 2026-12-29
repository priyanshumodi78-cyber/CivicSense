"""Tests for categories listing and secure image upload/retrieval endpoints."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.models import User
from tests.conftest import login_and_get_headers

# Minimal valid PNG header + IHDR + IDAT/IEND bytes.
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
VALID_JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
VALID_WEBP_BYTES = b"RIFF\x18\x00\x00\x00WEBPVP8 \x0c\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"


def test_list_categories_returns_seeded_categories(client: TestClient) -> None:
    resp = client.get("/api/v1/categories")
    assert resp.status_code == 200, resp.text
    names = [item["name"] for item in resp.json()]
    assert names == [
        "Pothole",
        "Garbage",
        "Broken Streetlight",
        "Water Leakage",
        "Damaged Road",
        "Drainage Problem",
        "Other",
    ]


def test_upload_requires_authentication(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/uploads/images",
        files={"file": ("photo.png", VALID_PNG_BYTES, "image/png")},
    )
    assert resp.status_code == 401


def test_upload_valid_images_and_safe_retrieval(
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

    for orig_name, content, expected_type in [
        ("../../evil.png", VALID_PNG_BYTES, "image/png"),
        ("road.jpg", VALID_JPEG_BYTES, "image/jpeg"),
        ("drain.webp", VALID_WEBP_BYTES, "image/webp"),
    ]:
        upload = client.post(
            "/api/v1/uploads/images",
            headers=headers,
            files={"file": (orig_name, content, expected_type)},
        )
        assert upload.status_code == 201, upload.text
        data = upload.json()
        assert data["content_type"] == expected_type
        assert "evil" not in data["filename"]
        assert ".." not in data["filename"]
        assert data["url"].startswith("/api/v1/uploads/images/")

        fetch = client.get(data["url"], headers=headers)
        assert fetch.status_code == 200
        assert fetch.headers.get("x-content-type-options") == "nosniff"
        assert "private" in fetch.headers.get("cache-control", "")
        assert fetch.headers.get("content-type", "").startswith(expected_type)
        assert fetch.content == content


def test_upload_rejects_spoofed_and_oversized_files(
    client: TestClient,
    citizen_user: User,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    get_settings.cache_clear()
    headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )

    # Spoofed HTML file disguised as JPEG.
    spoofed = client.post(
        "/api/v1/uploads/images",
        headers=headers,
        files={"file": ("fake.jpg", b"<html><script>alert(1)</script></html>", "image/jpeg")},
    )
    assert spoofed.status_code == 400

    # Oversized payload (> 1 MB).
    oversized = client.post(
        "/api/v1/uploads/images",
        headers=headers,
        files={"file": ("huge.png", VALID_PNG_BYTES + (b"0" * (1024 * 1024 + 10)), "image/png")},
    )
    assert oversized.status_code == 400

    # Path traversal retrieval rejected (unauthenticated -> 401; authenticated -> 404/422).
    traversal = client.get("/api/v1/uploads/images/..%2F..%2Fetc%2Fpasswd", headers=headers)
    assert traversal.status_code in {404, 422}
