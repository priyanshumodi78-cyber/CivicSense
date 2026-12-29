"""PostGIS spatial aggregation and DBSCAN hotspot detection queries."""

from collections import defaultdict

from geoalchemy2 import Geometry
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.models.civic_issue import CivicIssue
from app.models.enums import IssueSeverity, IssueStatus
from app.models.issue_category import IssueCategory

_GEOM_4326 = cast(CivicIssue.location, Geometry(geometry_type="POINT", srid=4326))
_OPEN_STATUSES = (IssueStatus.REPORTED, IssueStatus.VERIFIED, IssueStatus.IN_PROGRESS)
_HIGH_SEVERITIES = (IssueSeverity.HIGH, IssueSeverity.CRITICAL)
_MAX_GRID_CELLS = 500
_MAX_HOTSPOTS = 100


def fetch_geographic_distribution(
    db: Session,
    conditions: list[ColumnElement[bool]],
    *,
    grid_size_degrees: float = 0.01,
) -> list[dict]:
    """Aggregate complaints onto a PostGIS ST_SnapToGrid cell grid (bounded to 500 cells)."""
    snapped = func.ST_SnapToGrid(_GEOM_4326, grid_size_degrees)
    cell_x = func.ST_X(snapped)
    cell_y = func.ST_Y(snapped)

    stmt = (
        select(
            cell_y.label("lat"),
            cell_x.label("lon"),
            func.count(CivicIssue.id).label("total"),
            func.count(CivicIssue.id)
            .filter(CivicIssue.status == IssueStatus.RESOLVED)
            .label("resolved"),
            func.count(CivicIssue.id)
            .filter(CivicIssue.status.in_(_OPEN_STATUSES))
            .label("pending"),
            func.count(CivicIssue.id)
            .filter(CivicIssue.severity.in_(_HIGH_SEVERITIES))
            .label("high_critical"),
        )
        .group_by(cell_y, cell_x)
        .order_by(func.count(CivicIssue.id).desc())
        .limit(_MAX_GRID_CELLS)
    )
    if conditions:
        stmt = stmt.where(*conditions)

    cell_rows = db.execute(stmt).mappings().all()
    if not cell_rows:
        return []

    # Secondary bounded breakdown for category & severity counts per grid cell.
    cat_stmt = (
        select(
            cell_y.label("lat"),
            cell_x.label("lon"),
            IssueCategory.name.label("cat_name"),
            func.count(CivicIssue.id).label("cnt"),
        )
        .select_from(CivicIssue)
        .join(IssueCategory, CivicIssue.category_id == IssueCategory.id)
        .group_by(cell_y, cell_x, IssueCategory.name)
    )
    sev_stmt = (
        select(
            cell_y.label("lat"),
            cell_x.label("lon"),
            CivicIssue.severity.label("sev"),
            func.count(CivicIssue.id).label("cnt"),
        )
        .group_by(cell_y, cell_x, CivicIssue.severity)
    )
    if conditions:
        cat_stmt = cat_stmt.where(*conditions)
        sev_stmt = sev_stmt.where(*conditions)

    cat_map: dict[tuple[float, float], dict[str, int]] = defaultdict(dict)
    for r in db.execute(cat_stmt).all():
        key = (round(float(r[0]), 6), round(float(r[1]), 6))
        cat_map[key][str(r[2])] = int(r[3] or 0)

    sev_map: dict[tuple[float, float], dict[str, int]] = defaultdict(dict)
    for r in db.execute(sev_stmt).all():
        key = (round(float(r[0]), 6), round(float(r[1]), 6))
        sev_map[key][r[2].value] = int(r[3] or 0)

    cells: list[dict] = []
    for row in cell_rows:
        lat = round(float(row["lat"]), 6)
        lon = round(float(row["lon"]), 6)
        key = (lat, lon)
        categories = cat_map.get(key, {})
        dominant = max(categories, key=lambda k: categories[k]) if categories else None
        cells.append(
            {
                "cell_id": f"{lat:.4f},{lon:.4f}",
                "latitude": lat,
                "longitude": lon,
                "total_count": int(row["total"] or 0),
                "resolved_count": int(row["resolved"] or 0),
                "pending_count": int(row["pending"] or 0),
                "high_critical_count": int(row["high_critical"] or 0),
                "dominant_category": dominant,
                "category_counts": categories,
                "severity_counts": sev_map.get(key, {}),
            }
        )
    return cells


def fetch_hotspots(
    db: Session,
    conditions: list[ColumnElement[bool]],
    *,
    eps_meters: float = 500.0,
    min_points: int = 2,
) -> list[dict]:
    """Detect spatial complaint clusters using PostGIS ST_ClusterDBSCAN (EPSG:3857 meters)."""
    geom_3857 = func.ST_Transform(_GEOM_4326, 3857)
    cluster_id_expr = func.ST_ClusterDBSCAN(
        geom_3857,
        eps_meters,
        min_points,
    ).over()

    clustered_subq = (
        select(
            CivicIssue.id.label("issue_id"),
            CivicIssue.severity.label("severity"),
            CivicIssue.status.label("status"),
            IssueCategory.name.label("category_name"),
            _GEOM_4326.label("geom_4326"),
            geom_3857.label("geom_3857"),
            cluster_id_expr.label("cluster_id"),
        )
        .select_from(CivicIssue)
        .join(IssueCategory, CivicIssue.category_id == IssueCategory.id)
    )
    if conditions:
        clustered_subq = clustered_subq.where(*conditions)
    cte = clustered_subq.cte("clustered_issues")

    centroid_4326 = func.ST_Centroid(func.ST_Collect(cte.c.geom_4326))
    # Approximate radius in meters as max distance from cluster centroid in EPSG:3857.
    collected_3857 = func.ST_Collect(cte.c.geom_3857)
    centroid_3857 = func.ST_Centroid(collected_3857)
    spread_stmt = (
        select(
            cte.c.cluster_id,
            func.ST_Y(centroid_4326).label("lat"),
            func.ST_X(centroid_4326).label("lon"),
            func.count(cte.c.issue_id).label("cnt"),
            func.count(cte.c.issue_id)
            .filter(cte.c.status.in_(_OPEN_STATUSES))
            .label("pending_cnt"),
            func.count(cte.c.issue_id)
            .filter(cte.c.status == IssueStatus.RESOLVED)
            .label("resolved_cnt"),
            func.count(cte.c.issue_id)
            .filter(cte.c.severity.in_(_HIGH_SEVERITIES))
            .label("high_critical_cnt"),
            func.ST_MaxDistance(collected_3857, centroid_3857).label("radius_m"),
        )
        .where(cte.c.cluster_id.is_not(None))
        .group_by(cte.c.cluster_id)
        .order_by(func.count(cte.c.issue_id).desc())
        .limit(_MAX_HOTSPOTS)
    )
    cluster_rows = db.execute(spread_stmt).mappings().all()
    if not cluster_rows:
        return []

    cat_stmt = (
        select(
            cte.c.cluster_id,
            cte.c.category_name,
            func.count(cte.c.issue_id).label("cnt"),
        )
        .where(cte.c.cluster_id.is_not(None))
        .group_by(cte.c.cluster_id, cte.c.category_name)
    )
    cat_by_cluster: dict[int, dict[str, int]] = defaultdict(dict)
    for r in db.execute(cat_stmt).all():
        cat_by_cluster[int(r[0])][str(r[1])] = int(r[2] or 0)

    hotspots: list[dict] = []
    for row in cluster_rows:
        cid = int(row["cluster_id"])
        cats = cat_by_cluster.get(cid, {})
        dominant = max(cats, key=lambda k: cats[k]) if cats else None
        raw_radius = float(row["radius_m"] or 0.0)
        hotspots.append(
            {
                "cluster_id": cid,
                "latitude": round(float(row["lat"]), 6),
                "longitude": round(float(row["lon"]), 6),
                "complaint_count": int(row["cnt"] or 0),
                "pending_count": int(row["pending_cnt"] or 0),
                "resolved_count": int(row["resolved_cnt"] or 0),
                "high_critical_count": int(row["high_critical_cnt"] or 0),
                "radius_meters": round(max(eps_meters * 0.25, raw_radius), 1),
                "dominant_category": dominant,
                "category_counts": cats,
            }
        )
    return hotspots
