"""Dual-portal RBAC, PostGIS jurisdiction routing, assignments, and notification tests."""

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import IssueCategory, User, UserRole
from tests.conftest import login_and_get_headers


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


def _create_super_admin(db_session: Session) -> User:
    user = User(
        full_name="Platform Super Admin",
        email="superadmin@example.com",
        hashed_password=hash_password("SuperPass123"),
        employee_id="EMP-SUPER-001",
        role=UserRole.SUPER_ADMIN,
        is_active=True,
        is_verified=True,
        official_verified=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def test_jurisdiction_gist_index_and_dual_portal_login(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
) -> None:
    indexes = db_session.execute(
        text(
            "SELECT indexname FROM pg_indexes "
            "WHERE tablename = 'jurisdictions' AND indexdef ILIKE '%gist%'"
        )
    ).scalars().all()
    assert "idx_jurisdictions_boundary_gist" in indexes

    super_admin = _create_super_admin(db_session)

    # Citizen cannot sign into government portal.
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": citizen_user.email, "password": "CitizenPass123", "portal": "government"},
        ).status_code
        == 401
    )

    # Government user cannot sign into citizen portal.
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": super_admin.email, "password": "SuperPass123", "portal": "citizen"},
        ).status_code
        == 401
    )

    # Government user signs into government portal; employee_id is NEVER exposed.
    gov_login = client.post(
        "/api/v1/auth/login",
        json={"email": super_admin.email, "password": "SuperPass123", "portal": "government"},
    )
    assert gov_login.status_code == 200, gov_login.text
    assert gov_login.json()["portal"] == "government"
    assert "employee_id" not in gov_login.json()["user"]

    # Citizen self-registration ignores attempted role escalation.
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Sneaky Citizen",
            "email": "sneaky@example.com",
            "password": "StrongPassword123",
            "role": "super_admin",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["role"] == "citizen"
    assert "employee_id" not in reg.json()

    # Citizen cannot access government endpoints.
    cit_headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )
    assert client.get("/api/v1/government/authorities", headers=cit_headers).status_code == 403

    # Unverified government official cannot log in or access gov endpoints.
    unverified = User(
        full_name="Pending Official",
        email="pending@example.com",
        hashed_password=hash_password("OfficialPass123"),
        employee_id="EMP-PEND-01",
        role=UserRole.GOVERNMENT_OFFICIAL,
        is_active=True,
        is_verified=False,
        official_verified=False,
    )
    db_session.add(unverified)
    db_session.commit()
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "pending@example.com", "password": "OfficialPass123", "portal": "government"},
        ).status_code
        == 401
    )


def test_authority_hierarchy_jurisdiction_validation_and_auto_routing(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    _create_super_admin(db_session)
    sa_headers, _ = login_and_get_headers(
        client, email="superadmin@example.com", password="SuperPass123"
    )
    cit_headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )

    # Create parent (District) and child (Municipal Corporation) authorities.
    district = client.post(
        "/api/v1/government/authorities",
        headers=sa_headers,
        json={
            "name": "Sample District Administration",
            "authority_type": "district_administration",
            "official_code": "DIST-SAMPLE-01",
            "state": "Sample State",
            "district": "Sample District",
        },
    )
    assert district.status_code == 201, district.text
    district_id = district.json()["id"]

    muni = client.post(
        "/api/v1/government/authorities",
        headers=sa_headers,
        json={
            "name": "Sample Municipal Corporation",
            "authority_type": "municipal_corporation",
            "parent_authority_id": district_id,
            "official_code": "MUNI-SAMPLE-01",
            "state": "Sample State",
            "district": "Sample District",
        },
    )
    assert muni.status_code == 201, muni.text
    muni_id = muni.json()["id"]

    # Reject hierarchy cycle.
    cycle = client.patch(
        f"/api/v1/government/authorities/{district_id}",
        headers=sa_headers,
        json={"parent_authority_id": muni_id},
    )
    assert cycle.status_code == 400

    # Reject invalid self-intersecting bowtie polygon.
    invalid_poly = {
        "type": "Polygon",
        "coordinates": [[[0, 0], [2, 2], [2, 0], [0, 2], [0, 0]]],
    }
    bad_jur = client.post(
        "/api/v1/government/jurisdictions",
        headers=sa_headers,
        json={"authority_id": muni_id, "name": "Invalid Bowtie", "geojson": invalid_poly},
    )
    assert bad_jur.status_code == 400

    # Add overlapping boundaries: District covers [77.0..78.0, 12.0..13.0],
    # Municipal covers inner box [77.5..77.7, 12.9..13.0].
    assert (
        client.post(
            "/api/v1/government/jurisdictions",
            headers=sa_headers,
            json={
                "authority_id": district_id,
                "name": "District Wide Boundary",
                "geojson": _make_rect(77.0, 12.0, 78.0, 13.0),
                "routing_priority": 0,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/government/jurisdictions",
            headers=sa_headers,
            json={
                "authority_id": muni_id,
                "name": "Municipal Core Boundary",
                "geojson": _make_rect(77.5, 12.9, 77.7, 13.0),
                "routing_priority": 0,
            },
        ).status_code
        == 201
    )

    # Create department & category mapping for Municipal Corp only.
    roads_dept = client.post(
        "/api/v1/government/departments",
        headers=sa_headers,
        json={
            "authority_id": muni_id,
            "name": "Roads and Public Works",
            "department_code": "rpw",
        },
    )
    assert roads_dept.status_code == 201, roads_dept.text
    assert roads_dept.json()["department_code"] == "RPW"
    roads_dept_id = roads_dept.json()["id"]

    pothole_id = seeded_categories["Pothole"].id
    mapping = client.post(
        "/api/v1/government/mappings",
        headers=sa_headers,
        json={
            "authority_id": muni_id,
            "category_id": pothole_id,
            "department_id": roads_dept_id,
        },
    )
    assert mapping.status_code == 201, mapping.text

    # 1. Issue inside overlapping Municipal + District area -> child Municipal wins + dept mapped.
    routed_issue = client.post(
        "/api/v1/issues/",
        headers=cit_headers,
        json={
            "category_id": pothole_id,
            "title": "Main road pothole",
            "description": "Inside municipal boundary.",
            "latitude": 12.95,
            "longitude": 77.60,
        },
    )
    assert routed_issue.status_code == 201, routed_issue.text
    body = routed_issue.json()
    assert body["assignment_status"] == "department_assigned"
    assert body["assigned_authority"]["id"] == muni_id
    assert body["assigned_department"]["id"] == roads_dept_id

    # 2. Point EXACTLY on the boundary edge -> ST_Covers includes boundary!
    boundary_issue = client.post(
        "/api/v1/issues/",
        headers=cit_headers,
        json={
            "category_id": pothole_id,
            "title": "Boundary edge pothole",
            "description": "Right on municipal edge.",
            "latitude": 12.90,
            "longitude": 77.50,
        },
    )
    assert boundary_issue.status_code == 201, boundary_issue.text
    assert boundary_issue.json()["assigned_authority"]["id"] == muni_id

    # 3. Point outside all jurisdictions -> stays unassigned (never silently misrouted).
    outside_issue = client.post(
        "/api/v1/issues/",
        headers=cit_headers,
        json={
            "category_id": pothole_id,
            "title": "Outside jurisdiction pothole",
            "description": "No verified boundary covers this point.",
            "latitude": 19.076,
            "longitude": 72.877,
        },
    )
    assert outside_issue.status_code == 201, outside_issue.text
    assert outside_issue.json()["assignment_status"] == "unassigned"
    assert outside_issue.json()["assigned_authority"] is None
    assert outside_issue.json()["assigned_department"] is None


def test_ambiguous_overlapping_jurisdictions_need_manual_review(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    _create_super_admin(db_session)
    sa_headers, _ = login_and_get_headers(
        client, email="superadmin@example.com", password="SuperPass123"
    )
    cit_headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )

    auth_a = client.post(
        "/api/v1/government/authorities",
        headers=sa_headers,
        json={"name": "Authority Alpha", "authority_type": "municipality", "state": "S1"},
    ).json()
    auth_b = client.post(
        "/api/v1/government/authorities",
        headers=sa_headers,
        json={"name": "Authority Beta", "authority_type": "municipality", "state": "S1"},
    ).json()

    # Identical polygons with identical priority & depth -> ambiguous overlap.
    poly = _make_rect(76.0, 11.0, 76.5, 11.5)
    client.post(
        "/api/v1/government/jurisdictions",
        headers=sa_headers,
        json={"authority_id": auth_a["id"], "name": "Alpha Box", "geojson": poly, "routing_priority": 0},
    )
    client.post(
        "/api/v1/government/jurisdictions",
        headers=sa_headers,
        json={"authority_id": auth_b["id"], "name": "Beta Box", "geojson": poly, "routing_priority": 0},
    )

    issue = client.post(
        "/api/v1/issues/",
        headers=cit_headers,
        json={
            "category_id": seeded_categories["Garbage"].id,
            "title": "Ambiguous border waste",
            "description": "Inside equally ranked overlapping zones.",
            "latitude": 11.25,
            "longitude": 76.25,
        },
    )
    assert issue.status_code == 201
    assert issue.json()["assignment_status"] == "needs_manual_review"
    assert issue.json()["assigned_authority"] is None


def test_cross_authority_isolation_assignments_sanitization_and_notifications(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    _create_super_admin(db_session)
    sa_headers, _ = login_and_get_headers(
        client, email="superadmin@example.com", password="SuperPass123"
    )
    cit_headers, _ = login_and_get_headers(
        client, email=citizen_user.email, password="CitizenPass123"
    )

    # Set up Authority A (with Roads dept + official + admin) and Authority B (with official).
    auth_a = client.post(
        "/api/v1/government/authorities",
        headers=sa_headers,
        json={"name": "Authority A", "authority_type": "municipality", "state": "State X"},
    ).json()
    auth_b = client.post(
        "/api/v1/government/authorities",
        headers=sa_headers,
        json={"name": "Authority B", "authority_type": "municipality", "state": "State Y"},
    ).json()
    dept_a = client.post(
        "/api/v1/government/departments",
        headers=sa_headers,
        json={"authority_id": auth_a["id"], "name": "Water Supply", "department_code": "WTR"},
    ).json()

    client.post(
        "/api/v1/government/jurisdictions",
        headers=sa_headers,
        json={
            "authority_id": auth_a["id"],
            "name": "Zone A",
            "geojson": _make_rect(75.0, 10.0, 75.5, 10.5),
        },
    )
    water_cat_id = seeded_categories["Water Leakage"].id
    client.post(
        "/api/v1/government/mappings",
        headers=sa_headers,
        json={"authority_id": auth_a["id"], "category_id": water_cat_id, "department_id": dept_a["id"]},
    )

    # Create government official accounts through admin-only endpoint.
    off_a = client.post(
        "/api/v1/government/officials/accounts",
        headers=sa_headers,
        json={
            "full_name": "Official A",
            "email": "official.a@example.com",
            "password": "OfficialPass123",
            "role": "government_official",
            "employee_id": "EMP-A-100",
            "official_verified": True,
        },
    ).json()
    off_b = client.post(
        "/api/v1/government/officials/accounts",
        headers=sa_headers,
        json={
            "full_name": "Official B",
            "email": "official.b@example.com",
            "password": "OfficialPass123",
            "role": "government_official",
            "employee_id": "EMP-B-200",
            "official_verified": True,
        },
    ).json()
    admin_a = client.post(
        "/api/v1/government/officials/accounts",
        headers=sa_headers,
        json={
            "full_name": "Admin A",
            "email": "admin.a@example.com",
            "password": "OfficialPass123",
            "role": "authority_admin",
            "employee_id": "EMP-A-ADM",
            "official_verified": True,
        },
    ).json()

    # Assign active verified memberships.
    client.post(
        "/api/v1/government/officials",
        headers=sa_headers,
        json={
            "user_id": off_a["id"],
            "authority_id": auth_a["id"],
            "department_id": dept_a["id"],
            "designation": "Water Engineer",
            "is_verified": True,
        },
    )
    client.post(
        "/api/v1/government/officials",
        headers=sa_headers,
        json={
            "user_id": admin_a["id"],
            "authority_id": auth_a["id"],
            "designation": "Municipal Commissioner",
            "is_verified": True,
        },
    )
    client.post(
        "/api/v1/government/officials",
        headers=sa_headers,
        json={
            "user_id": off_b["id"],
            "authority_id": auth_b["id"],
            "designation": "Inspector B",
            "is_verified": True,
        },
    )

    off_a_headers, _ = login_and_get_headers(
        client, email="official.a@example.com", password="OfficialPass123"
    )
    off_b_headers, _ = login_and_get_headers(
        client, email="official.b@example.com", password="OfficialPass123"
    )
    admin_a_headers, _ = login_and_get_headers(
        client, email="admin.a@example.com", password="OfficialPass123"
    )

    # Citizen submits issue inside Zone A -> auto-routed to Authority A / Water Supply.
    issue = client.post(
        "/api/v1/issues/",
        headers=cit_headers,
        json={
            "category_id": water_cat_id,
            "title": "Burst water pipe",
            "description": "Heavy water leakage on main street.",
            "latitude": 10.2,
            "longitude": 75.2,
        },
    ).json()
    issue_id = issue["id"]

    # Admin A received automatic authority assignment notification.
    admin_a_notifs = client.get("/api/v1/notifications", headers=admin_a_headers).json()
    assert any(n["notification_type"] == "issue_assigned_authority" for n in admin_a_notifs)

    # Official B CANNOT see or access Authority A's issue, authority, or officials.
    assert client.get("/api/v1/government/assignments", headers=off_b_headers).json()["total"] == 0
    assert client.get(f"/api/v1/issues/{issue_id}", headers=off_b_headers).status_code == 403
    assert client.get(f"/api/v1/government/authorities/{auth_a['id']}", headers=off_b_headers).status_code == 403
    assert (
        client.get(
            "/api/v1/government/officials",
            headers=off_b_headers,
            params={"authority_id": auth_a["id"]},
        ).status_code
        == 403
    )

    # Official A CAN see Authority A / Water Supply issue.
    assert client.get("/api/v1/government/assignments", headers=off_a_headers).json()["total"] == 1

    # Admin A assigns issue specifically to Official A.
    assigned = client.post(
        "/api/v1/government/assignments",
        headers=admin_a_headers,
        json={
            "issue_id": issue_id,
            "authority_id": auth_a["id"],
            "department_id": dept_a["id"],
            "assigned_to_user_id": off_a["id"],
            "remarks": "Dispatch repair crew.",
        },
    )
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["assignment_status"] == "official_assigned"

    # Official A receives notification.
    off_a_notifs = client.get("/api/v1/notifications", headers=off_a_headers).json()
    assert any(n["notification_type"] == "issue_assigned_official" for n in off_a_notifs)

    # Official A adds an INTERNAL status update -> hidden from citizen!
    internal_upd = client.patch(
        f"/api/v1/issues/{issue_id}",
        headers=off_a_headers,
        json={
            "status": "verified",
            "remarks": "Internal vendor quote pending",
            "is_internal": True,
        },
    )
    assert internal_upd.status_code == 200
    assert any(h["is_internal"] for h in internal_upd.json()["status_history"])

    cit_view = client.get(f"/api/v1/issues/{issue_id}", headers=cit_headers).json()
    assert all(not h["is_internal"] for h in cit_view["status_history"])
    assert all("vendor quote" not in (h["remarks"] or "") for h in cit_view["status_history"])

    # Platform admin reassigns issue to Authority B -> citizen & Official B/Admin notified.
    reassigned = client.post(
        f"/api/v1/government/assignments/{issue_id}/reassign",
        headers=sa_headers,
        json={
            "authority_id": auth_b["id"],
            "assigned_to_user_id": off_b["id"],
            "remarks": "Boundary correction transfer.",
        },
    )
    assert reassigned.status_code == 201, reassigned.text
    assert reassigned.json()["assignment_status"] == "reassigned"

    # Official A loses access after reassignment; Official B gains access.
    assert client.get(f"/api/v1/issues/{issue_id}", headers=off_a_headers).status_code == 403
    assert client.get(f"/api/v1/issues/{issue_id}", headers=off_b_headers).status_code == 200

    # Citizen notification read / read-all flow (and cross-user isolation).
    cit_notifs = client.get("/api/v1/notifications", headers=cit_headers).json()
    assert len(cit_notifs) >= 2
    first_id = cit_notifs[0]["id"]
    assert client.patch(f"/api/v1/notifications/{first_id}/read", headers=off_b_headers).status_code == 404
    marked = client.patch(f"/api/v1/notifications/{first_id}/read", headers=cit_headers)
    assert marked.status_code == 200 and marked.json()["is_read"] is True
    read_all = client.patch("/api/v1/notifications/read-all", headers=cit_headers)
    assert read_all.status_code == 200 and read_all.json()["updated_count"] >= 1
    assert client.get("/api/v1/notifications?unread_only=true", headers=cit_headers).json() == []
