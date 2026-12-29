"""Civic issue CRUD, authorization, PostGIS nearby queries, and status workflow tests."""

from fastapi.testclient import TestClient

from app.models import IssueCategory, User
from tests.conftest import login_and_get_headers


def _create_issue(
    client: TestClient,
    headers: dict[str, str],
    *,
    category_id: int,
    title: str = "Road pothole",
    description: str = "Deep pothole near intersection.",
    latitude: float = 12.9716,
    longitude: float = 77.5946,
    severity: str = "high",
    address: str | None = "MG Road, Bengaluru",
) -> dict:
    resp = client.post(
        "/api/v1/issues/",
        headers=headers,
        json={
            "category_id": category_id,
            "title": title,
            "description": description,
            "latitude": latitude,
            "longitude": longitude,
            "severity": severity,
            "address": address,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_issue_and_invalid_inputs(
    client: TestClient,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )
    cat = seeded_categories["Pothole"]

    issue = _create_issue(client, headers, category_id=cat.id)
    assert issue["status"] == "reported"
    assert issue["category_name"] == "Pothole"
    assert abs(issue["latitude"] - 12.9716) < 1e-5
    assert abs(issue["longitude"] - 77.5946) < 1e-5
    assert len(issue["status_history"]) == 1
    assert issue["status_history"][0]["old_status"] is None
    assert issue["status_history"][0]["new_status"] == "reported"

    bad_lat = client.post(
        "/api/v1/issues/",
        headers=headers,
        json={
            "category_id": cat.id,
            "title": "Bad latitude",
            "description": "Latitude out of bounds.",
            "latitude": 99.0,
            "longitude": 77.5,
        },
    )
    assert bad_lat.status_code == 422

    bad_lon = client.post(
        "/api/v1/issues/",
        headers=headers,
        json={
            "category_id": cat.id,
            "title": "Bad longitude",
            "description": "Longitude out of bounds.",
            "latitude": 12.9,
            "longitude": 185.0,
        },
    )
    assert bad_lon.status_code == 422

    bad_cat = client.post(
        "/api/v1/issues/",
        headers=headers,
        json={
            "category_id": 9999,
            "title": "Missing category",
            "description": "Category ID does not exist.",
            "latitude": 12.9,
            "longitude": 77.5,
        },
    )
    assert bad_cat.status_code == 400


def test_filtering_pagination_and_authorization(
    client: TestClient,
    citizen_user: User,
    other_citizen_user: User,
    admin_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    c1_headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )
    c2_headers, _ = login_and_get_headers(
        client, email=other_citizen_user.email, password="OtherPass123"
    )
    admin_headers, _ = login_and_get_headers(
        client, email=admin_user.email, password="AdminPass123"
    )

    pothole_id = seeded_categories["Pothole"].id
    garbage_id = seeded_categories["Garbage"].id

    issue_a = _create_issue(
        client, c1_headers, category_id=pothole_id, title="Issue A", severity="high"
    )
    issue_b = _create_issue(
        client, c1_headers, category_id=garbage_id, title="Issue B", severity="low"
    )
    issue_c = _create_issue(
        client, c2_headers, category_id=pothole_id, title="Issue C", severity="critical"
    )

    # Citizens only see their own issues on GET /issues/ and GET /issues/my.
    c1_list = client.get("/api/v1/issues/", headers=c1_headers)
    assert c1_list.status_code == 200
    assert c1_list.json()["total"] == 2
    assert {item["id"] for item in c1_list.json()["items"]} == {issue_a["id"], issue_b["id"]}

    c1_my = client.get("/api/v1/issues/my", headers=c1_headers)
    assert c1_my.status_code == 200
    assert c1_my.json()["total"] == 2

    # Citizen cannot view or edit another citizen's issue.
    assert client.get(f"/api/v1/issues/{issue_c['id']}", headers=c1_headers).status_code == 403
    assert (
        client.patch(
            f"/api/v1/issues/{issue_c['id']}",
            headers=c1_headers,
            json={"title": "Tampered"},
        ).status_code
        == 403
    )

    # Admin sees all issues with pagination and filters.
    admin_page = client.get(
        "/api/v1/issues/",
        headers=admin_headers,
        params={"page": 1, "page_size": 2},
    )
    assert admin_page.status_code == 200
    assert admin_page.json()["total"] == 3
    assert admin_page.json()["total_pages"] == 2
    assert len(admin_page.json()["items"]) == 2

    filtered = client.get(
        "/api/v1/issues/",
        headers=admin_headers,
        params={"category_id": pothole_id, "severity": "critical"},
    )
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()["items"]] == [issue_c["id"]]


def test_nearby_postgis_spatial_query_and_validation(
    client: TestClient,
    citizen_user: User,
    admin_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    c_headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )
    a_headers, _ = login_and_get_headers(
        client, email=admin_user.email, password="AdminPass123"
    )
    cat_id = seeded_categories["Water Leakage"].id

    # Origin: 12.9716, 77.5946
    near = _create_issue(
        client,
        c_headers,
        category_id=cat_id,
        title="Near leak (~220m)",
        latitude=12.9736,
        longitude=77.5946,
    )
    mid = _create_issue(
        client,
        c_headers,
        category_id=cat_id,
        title="Mid leak (~1.1km)",
        latitude=12.9816,
        longitude=77.5946,
    )
    _create_issue(
        client,
        c_headers,
        category_id=cat_id,
        title="Far leak (~11km)",
        latitude=13.0716,
        longitude=77.5946,
    )

    resp = client.get(
        "/api/v1/issues/nearby",
        headers=a_headers,
        params={"latitude": 12.9716, "longitude": 77.5946, "radius": 2000},
    )
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert [item["id"] for item in items] == [near["id"], mid["id"]]
    assert items[0]["distance_meters"] < items[1]["distance_meters"]
    assert 150 < items[0]["distance_meters"] < 300
    assert 950 < items[1]["distance_meters"] < 1250

    bad_radius = client.get(
        "/api/v1/issues/nearby",
        headers=a_headers,
        params={"latitude": 12.9716, "longitude": 77.5946, "radius": 60000},
    )
    assert bad_radius.status_code == 422

    bad_coords = client.get(
        "/api/v1/issues/nearby",
        headers=a_headers,
        params={"latitude": -120.0, "longitude": 77.5946, "radius": 1000},
    )
    assert bad_coords.status_code == 422


def test_status_transition_validation_rbac_and_history(
    client: TestClient,
    citizen_user: User,
    admin_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    c_headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )
    a_headers, _ = login_and_get_headers(
        client, email=admin_user.email, password="AdminPass123"
    )
    issue = _create_issue(
        client,
        c_headers,
        category_id=seeded_categories["Broken Streetlight"].id,
        title="Dark lane lamp",
    )
    issue_id = issue["id"]

    # Citizen can edit metadata while reported.
    edit_ok = client.patch(
        f"/api/v1/issues/{issue_id}",
        headers=c_headers,
        json={"title": "Broken lamp near gate 2"},
    )
    assert edit_ok.status_code == 200
    assert edit_ok.json()["title"] == "Broken lamp near gate 2"

    # Citizen CANNOT mark issue resolved or verified.
    forbidden = client.patch(
        f"/api/v1/issues/{issue_id}",
        headers=c_headers,
        json={"status": "resolved"},
    )
    assert forbidden.status_code == 403

    # Admin CANNOT skip directly from reported -> resolved.
    invalid_skip = client.patch(
        f"/api/v1/issues/{issue_id}",
        headers=a_headers,
        json={"status": "resolved"},
    )
    assert invalid_skip.status_code == 400

    # Valid workflow: reported -> verified -> in_progress -> resolved.
    verified = client.patch(
        f"/api/v1/issues/{issue_id}",
        headers=a_headers,
        json={"status": "verified", "remarks": "Confirmed by field inspector."},
    )
    assert verified.status_code == 200
    assert verified.json()["status"] == "verified"

    # Citizen can no longer edit once verified.
    citizen_edit_after_verify = client.patch(
        f"/api/v1/issues/{issue_id}",
        headers=c_headers,
        json={"title": "Should be blocked"},
    )
    assert citizen_edit_after_verify.status_code == 403

    in_progress = client.patch(
        f"/api/v1/issues/{issue_id}",
        headers=a_headers,
        json={"status": "in_progress", "remarks": "Electrician dispatched."},
    )
    assert in_progress.status_code == 200
    assert in_progress.json()["status"] == "in_progress"

    resolved = client.patch(
        f"/api/v1/issues/{issue_id}",
        headers=a_headers,
        json={"status": "resolved", "remarks": "Lamp replaced."},
    )
    assert resolved.status_code == 200
    body = resolved.json()
    assert body["status"] == "resolved"
    assert body["resolved_at"] is not None

    history_statuses = [(h["old_status"], h["new_status"]) for h in body["status_history"]]
    assert history_statuses == [
        (None, "reported"),
        ("reported", "verified"),
        ("verified", "in_progress"),
        ("in_progress", "resolved"),
    ]
    assert body["status_history"][-1]["changed_by"] == str(admin_user.id)

    # Admin can reopen resolved -> in_progress (clears resolved_at).
    reopened = client.patch(
        f"/api/v1/issues/{issue_id}",
        headers=a_headers,
        json={"status": "in_progress", "remarks": "Flickering again."},
    )
    assert reopened.status_code == 200
    assert reopened.json()["resolved_at"] is None
