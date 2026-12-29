"""Phase 5 Analytics, PostGIS Geographic & Hotspot, and RBAC test suite."""

from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from fastapi.testclient import TestClient
from geoalchemy2.elements import WKTElement
import pytest
from sqlalchemy.orm import Session

from app.analytics.metrics import compute_resolution_rate
from app.core.config import get_settings
from app.core.security import hash_password
from app.models import (
    AssignmentStatus,
    AuthorityType,
    CivicIssue,
    GovernmentAuthority,
    GovernmentDepartment,
    GovernmentOfficialAssignment,
    IssueCategory,
    IssueSeverity,
    IssueStatus,
    Jurisdiction,
    User,
    UserRole,
)
from tests.conftest import login_and_get_headers


def _make_user(
    db: Session,
    *,
    email: str,
    password: str,
    role: UserRole,
    full_name: str,
    official_verified: bool = False,
) -> User:
    u = User(
        full_name=full_name,
        email=email,
        hashed_password=hash_password(password),
        role=role,
        is_active=True,
        is_verified=True,
        official_verified=official_verified,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _make_issue(
    db: Session,
    *,
    citizen_id: UUID,
    category_id: int,
    title: str,
    lat: float,
    lon: float,
    severity: IssueSeverity,
    status: IssueStatus,
    created_at: datetime,
    resolved_at: datetime | None = None,
    authority_id: UUID | None = None,
    department_id: UUID | None = None,
    jurisdiction_id: UUID | None = None,
    assignment_status: AssignmentStatus = AssignmentStatus.UNASSIGNED,
) -> CivicIssue:
    issue = CivicIssue(
        citizen_id=citizen_id,
        category_id=category_id,
        title=title,
        description=f"Description for {title}",
        location=WKTElement(f"POINT({lon} {lat})", srid=4326),
        severity=severity,
        status=status,
        created_at=created_at,
        updated_at=resolved_at or created_at,
        resolved_at=resolved_at,
        authority_id=authority_id,
        department_id=department_id,
        jurisdiction_id=jurisdiction_id,
        assignment_status=assignment_status,
    )
    db.add(issue)
    db.commit()
    db.refresh(issue)
    return issue


def test_resolution_rate_pure_formula_and_zero_denominators() -> None:
    assert compute_resolution_rate(resolved=0, total=0, rejected=0) == 0.0
    assert compute_resolution_rate(resolved=0, total=5, rejected=5) == 0.0
    assert compute_resolution_rate(resolved=2, total=5, rejected=1) == 50.0
    assert compute_resolution_rate(resolved=3, total=3, rejected=0) == 100.0


def test_empty_database_analytics_endpoints_and_openapi(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
) -> None:
    # Verify OpenAPI registration for all 8 Phase 5 routes.
    paths = client.get("/openapi.json").json()["paths"]
    for route in (
        "/api/v1/analytics/overview",
        "/api/v1/analytics/trends",
        "/api/v1/analytics/categories",
        "/api/v1/analytics/severity",
        "/api/v1/analytics/departments",
        "/api/v1/analytics/geographic-distribution",
        "/api/v1/analytics/hotspots",
        "/api/v1/analytics/citizen/me",
    ):
        assert route in paths, f"Missing OpenAPI route: {route}"

    sa = _make_user(
        db_session,
        email="sa.empty@example.com",
        password="SuperPass123",
        role=UserRole.SUPER_ADMIN,
        full_name="SA Empty",
        official_verified=True,
    )
    sa_h, _ = login_and_get_headers(client, email=sa.email, password="SuperPass123")
    cit_h, _ = login_and_get_headers(client, email=citizen_user.email, password="CitizenPass123")

    ov = client.get("/api/v1/analytics/overview", headers=sa_h)
    assert ov.status_code == 200
    assert ov.json()["total_complaints"] == 0
    assert ov.json()["resolution_rate"] == 0.0
    assert ov.json()["avg_resolution_time_hours"] is None

    tr = client.get("/api/v1/analytics/trends?aggregation_period=day", headers=sa_h)
    assert tr.status_code == 200
    assert tr.json()["points"] == []

    cats = client.get("/api/v1/analytics/categories", headers=sa_h)
    assert cats.status_code == 200
    assert cats.json()["total_complaints"] == 0
    assert len(cats.json()["categories"]) == 7

    sev = client.get("/api/v1/analytics/severity", headers=sa_h)
    assert sev.status_code == 200
    assert sev.json()["total_complaints"] == 0

    depts = client.get("/api/v1/analytics/departments", headers=sa_h)
    assert depts.status_code == 200
    assert depts.json()["departments"] == []

    geo = client.get("/api/v1/analytics/geographic-distribution", headers=sa_h)
    assert geo.status_code == 200
    assert geo.json()["total_cells"] == 0
    assert geo.json()["cells"] == []

    hs = client.get("/api/v1/analytics/hotspots", headers=sa_h)
    assert hs.status_code == 200
    assert hs.json()["total_hotspots"] == 0
    assert hs.json()["hotspots"] == []

    cit = client.get("/api/v1/analytics/citizen/me", headers=cit_h)
    assert cit.status_code == 200
    assert cit.json()["total_complaints"] == 0
    assert cit.json()["resolution_rate"] == 0.0
    assert cit.json()["trends"] == []


def test_analytics_kpis_trends_postgis_hotspots_and_rbac(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
    other_citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
) -> None:
    sa = _make_user(
        db_session,
        email="sa.an@example.com",
        password="SuperPass123",
        role=UserRole.SUPER_ADMIN,
        full_name="Platform Admin",
        official_verified=True,
    )
    auth_admin_a = _make_user(
        db_session,
        email="aa.an@example.com",
        password="OfficialPass123",
        role=UserRole.AUTHORITY_ADMIN,
        full_name="Authority A Admin",
        official_verified=True,
    )
    dept_off_roads = _make_user(
        db_session,
        email="roads.an@example.com",
        password="OfficialPass123",
        role=UserRole.DEPARTMENT_ADMIN,
        full_name="Roads Dept Admin",
        official_verified=True,
    )

    # Create two authorities, departments, and jurisdictions.
    auth_a = GovernmentAuthority(
        name="Alpha Municipality",
        authority_type=AuthorityType.MUNICIPALITY,
        state="StateA",
    )
    auth_b = GovernmentAuthority(
        name="Beta Municipality",
        authority_type=AuthorityType.MUNICIPALITY,
        state="StateB",
    )
    db_session.add_all([auth_a, auth_b])
    db_session.flush()

    dept_roads = GovernmentDepartment(
        authority_id=auth_a.id, name="Roads", department_code="RDS"
    )
    dept_sanitation = GovernmentDepartment(
        authority_id=auth_a.id, name="Sanitation", department_code="SAN"
    )
    dept_water = GovernmentDepartment(
        authority_id=auth_b.id, name="Water", department_code="WTR"
    )
    db_session.add_all([dept_roads, dept_sanitation, dept_water])
    db_session.flush()

    jur_a = Jurisdiction(
        authority_id=auth_a.id,
        name="Alpha Zone",
        boundary=WKTElement("MULTIPOLYGON(((77.5 12.9, 77.7 12.9, 77.7 13.1, 77.5 13.1, 77.5 12.9)))", srid=4326),
    )
    jur_b = Jurisdiction(
        authority_id=auth_b.id,
        name="Beta Zone",
        boundary=WKTElement("MULTIPOLYGON(((78.4 17.3, 78.6 17.3, 78.6 17.5, 78.4 17.5, 78.4 17.3)))", srid=4326),
    )
    db_session.add_all([jur_a, jur_b])
    db_session.add_all(
        [
            GovernmentOfficialAssignment(
                user_id=auth_admin_a.id,
                authority_id=auth_a.id,
                department_id=None,
                designation="Commissioner",
                is_verified=True,
                is_active=True,
            ),
            GovernmentOfficialAssignment(
                user_id=dept_off_roads.id,
                authority_id=auth_a.id,
                department_id=dept_roads.id,
                designation="Roads Head",
                is_verified=True,
                is_active=True,
            ),
        ]
    )
    db_session.commit()

    now = datetime.now(timezone.utc)
    d_minus_10 = now - timedelta(days=10)
    d_minus_5 = now - timedelta(days=5)
    d_minus_2 = now - timedelta(days=2)

    pothole_id = seeded_categories["Pothole"].id
    garbage_id = seeded_categories["Garbage"].id
    water_id = seeded_categories["Water Leakage"].id

    # Tight cluster of 3 issues in Alpha Zone (~50m apart, same 0.01° grid cell -> 1 DBSCAN cluster).
    _make_issue(
        db_session,
        citizen_id=citizen_user.id,
        category_id=pothole_id,
        title="Pothole 1",
        lat=12.9716,
        lon=77.5916,
        severity=IssueSeverity.HIGH,
        status=IssueStatus.RESOLVED,
        created_at=d_minus_10,
        resolved_at=d_minus_10 + timedelta(hours=24),
        authority_id=auth_a.id,
        department_id=dept_roads.id,
        jurisdiction_id=jur_a.id,
        assignment_status=AssignmentStatus.RESOLVED,
    )
    _make_issue(
        db_session,
        citizen_id=citizen_user.id,
        category_id=pothole_id,
        title="Pothole 2",
        lat=12.9720,
        lon=77.5920,
        severity=IssueSeverity.CRITICAL,
        status=IssueStatus.IN_PROGRESS,
        created_at=d_minus_5,
        authority_id=auth_a.id,
        department_id=dept_roads.id,
        jurisdiction_id=jur_a.id,
        assignment_status=AssignmentStatus.DEPARTMENT_ASSIGNED,
    )
    _make_issue(
        db_session,
        citizen_id=other_citizen_user.id,
        category_id=garbage_id,
        title="Garbage 1",
        lat=12.9718,
        lon=77.5918,
        severity=IssueSeverity.MEDIUM,
        status=IssueStatus.REJECTED,
        created_at=d_minus_2,
        authority_id=auth_a.id,
        department_id=dept_sanitation.id,
        jurisdiction_id=jur_a.id,
        assignment_status=AssignmentStatus.REJECTED,
    )
    # Isolated outlier in Beta Zone (should NOT join Alpha hotspot cluster).
    _make_issue(
        db_session,
        citizen_id=other_citizen_user.id,
        category_id=water_id,
        title="Water Leak Beta",
        lat=17.4000,
        lon=78.5000,
        severity=IssueSeverity.LOW,
        status=IssueStatus.REPORTED,
        created_at=d_minus_2,
        authority_id=auth_b.id,
        department_id=dept_water.id,
        jurisdiction_id=jur_b.id,
        assignment_status=AssignmentStatus.UNASSIGNED,
    )

    sa_h, _ = login_and_get_headers(client, email=sa.email, password="SuperPass123")
    aa_h, _ = login_and_get_headers(client, email=auth_admin_a.email, password="OfficialPass123")
    roads_h, _ = login_and_get_headers(client, email=dept_off_roads.email, password="OfficialPass123")
    cit_h, _ = login_and_get_headers(client, email=citizen_user.email, password="CitizenPass123")

    # 1. Unauthenticated -> 401; Citizen -> 403 on gov endpoints.
    assert client.get("/api/v1/analytics/overview").status_code == 401
    for path in (
        "/api/v1/analytics/overview",
        "/api/v1/analytics/trends",
        "/api/v1/analytics/categories",
        "/api/v1/analytics/severity",
        "/api/v1/analytics/departments",
        "/api/v1/analytics/geographic-distribution",
        "/api/v1/analytics/hotspots",
    ):
        assert client.get(path, headers=cit_h).status_code == 403

    # 2. Super admin sees platform-wide KPIs (4 total, 1 rejected -> 3 eligible, 1 resolved -> 33.33%).
    sa_ov = client.get("/api/v1/analytics/overview", headers=sa_h).json()
    assert sa_ov["total_complaints"] == 4
    assert sa_ov["resolved_complaints"] == 1
    assert sa_ov["rejected_complaints"] == 1
    assert sa_ov["in_progress_complaints"] == 1
    assert sa_ov["reported_complaints"] == 1
    assert sa_ov["unassigned_complaints"] == 1
    assert sa_ov["high_critical_complaints"] == 2
    assert sa_ov["resolution_rate"] == 33.33
    assert sa_ov["avg_resolution_time_hours"] == 24.0
    assert sa_ov["avg_pending_age_hours"] is not None

    # 3. Trends work for day, week, month.
    for agg in ("day", "week", "month"):
        tr = client.get(f"/api/v1/analytics/trends?aggregation_period={agg}", headers=sa_h)
        assert tr.status_code == 200
        assert sum(p["new_complaints"] for p in tr.json()["points"]) == 4
        assert sum(p["resolved_complaints"] for p in tr.json()["points"]) == 1

    # 4. Categories & Severity matrix.
    cats = client.get("/api/v1/analytics/categories", headers=sa_h).json()
    assert cats["total_complaints"] == 4
    pothole_row = next(c for c in cats["categories"] if c["category_name"] == "Pothole")
    assert pothole_row["count"] == 2
    assert pothole_row["percentage"] == 50.0

    sev = client.get("/api/v1/analytics/severity", headers=sa_h).json()
    assert sev["total_complaints"] == 4
    pothole_matrix = next(
        r for r in sev["category_severity_matrix"] if r["category_name"] == "Pothole"
    )
    assert pothole_matrix["severity_counts"]["high"] == 1
    assert pothole_matrix["severity_counts"]["critical"] == 1

    # 5. PostGIS grid density & DBSCAN hotspots.
    geo = client.get("/api/v1/analytics/geographic-distribution?grid_size_degrees=0.01", headers=sa_h).json()
    assert geo["total_cells"] == 2
    assert sum(c["total_count"] for c in geo["cells"]) == 4

    hs = client.get("/api/v1/analytics/hotspots?eps_meters=500&min_points=2", headers=sa_h).json()
    assert hs["total_hotspots"] == 1
    assert hs["hotspots"][0]["complaint_count"] == 3
    assert hs["hotspots"][0]["dominant_category"] == "Pothole"

    # 6. Department & Authority RBAC scoping.
    sa_depts = client.get("/api/v1/analytics/departments", headers=sa_h).json()
    assert len(sa_depts["departments"]) == 3
    assert len(sa_depts["authority_comparison"]) == 2
    assert all(d["overdue_complaints"] is None for d in sa_depts["departments"])

    aa_depts = client.get("/api/v1/analytics/departments", headers=aa_h).json()
    assert {d["department_name"] for d in aa_depts["departments"]} == {"Roads", "Sanitation"}
    assert [a["authority_name"] for a in aa_depts["authority_comparison"]] == ["Alpha Municipality"]
    # Authority A admin blocked from Beta authority/dept/jurisdiction.
    assert client.get(f"/api/v1/analytics/overview?authority_id={auth_b.id}", headers=aa_h).status_code == 403
    assert client.get(f"/api/v1/analytics/overview?department_id={dept_water.id}", headers=aa_h).status_code == 403
    assert client.get(f"/api/v1/analytics/overview?jurisdiction_id={jur_b.id}", headers=aa_h).status_code == 403

    roads_ov = client.get("/api/v1/analytics/overview", headers=roads_h).json()
    assert roads_ov["total_complaints"] == 2
    assert roads_ov["resolution_rate"] == 50.0
    # Roads admin blocked from Sanitation department and receives no authority_comparison.
    assert client.get(f"/api/v1/analytics/overview?department_id={dept_sanitation.id}", headers=roads_h).status_code == 403
    assert client.get("/api/v1/analytics/departments", headers=roads_h).json()["authority_comparison"] == []

    # 7. Citizen isolation: sees ONLY their own 2 complaints.
    cit_stats = client.get("/api/v1/analytics/citizen/me", headers=cit_h).json()
    assert cit_stats["total_complaints"] == 2
    assert cit_stats["resolved_complaints"] == 1
    assert cit_stats["in_progress_complaints"] == 1
    assert cit_stats["rejected_complaints"] == 0
    assert cit_stats["resolution_rate"] == 50.0


def test_analytics_validation_errors_and_rate_limiting(
    client: TestClient,
    citizen_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cit_h, _ = login_and_get_headers(client, email=citizen_user.email, password="CitizenPass123")

    # Inverted date range & overly wide range rejected with 400.
    assert (
        client.get(
            "/api/v1/analytics/citizen/me?start_date=2026-05-10&end_date=2026-05-01",
            headers=cit_h,
        ).status_code
        == 400
    )
    too_old = (date.today() - timedelta(days=500)).isoformat()
    today = date.today().isoformat()
    assert (
        client.get(
            f"/api/v1/analytics/citizen/me?start_date={too_old}&end_date={today}",
            headers=cit_h,
        ).status_code
        == 400
    )
    # Invalid period rejected with 422.
    assert (
        client.get(
            "/api/v1/analytics/citizen/me?aggregation_period=yearly",
            headers=cit_h,
        ).status_code
        == 422
    )

    # Rate limit returns 429 + Retry-After.
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_ANALYTICS_MAX", "2")
    monkeypatch.setenv("RATE_LIMIT_ANALYTICS_WINDOW_SECONDS", "60")
    get_settings.cache_clear()
    assert client.get("/api/v1/analytics/citizen/me", headers=cit_h).status_code == 200
    assert client.get("/api/v1/analytics/citizen/me", headers=cit_h).status_code == 200
    blocked = client.get("/api/v1/analytics/citizen/me", headers=cit_h)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
