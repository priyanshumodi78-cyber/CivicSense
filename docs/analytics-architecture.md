# CivicSense — Analytics, Visualization & Intelligence Architecture (Phase 5)

> **Status:** Implemented and verified against PostgreSQL 16 + PostGIS 3.4 (**zero schema migrations required**; remains at `0004_ai_predictions`).
> **Data Integrity:** All metrics are computed live via SQL/PostGIS aggregations over real database records. Zero fabricated records, demo statistics, or fake SLA deadlines are produced.

---

## 1. Backend Module Layout (`backend/app/analytics/`)

```text
backend/app/analytics/
├── __init__.py
├── metrics.py       # Pure formulas, zero-denominator guards, KPI definitions
├── queries.py       # Centralized RBAC scoping, date bounds & filter validation
├── aggregations.py  # SQLAlchemy aggregates (KPIs, trends, categories, severity, depts, authorities)
├── geographic.py    # PostGIS ST_SnapToGrid density & ST_ClusterDBSCAN hotspot detection
└── service.py       # Orchestration layer returning typed Pydantic v2 DTOs
```

HTTP layer:
- `backend/app/schemas/analytics.py`
- `backend/app/api/v1/endpoints/analytics.py` (registered in `app/api/v1/router.py`)

---

## 2. KPI Definitions & Formulas

| KPI | Definition | Edge-Case Handling |
|---|---|---|
| `total_complaints` | `COUNT(id)` within authorized scope & filters | `0` when empty |
| `reported` / `verified` / `in_progress` / `resolved` / `rejected` | Conditional `COUNT(id) FILTER (WHERE status = ...)` | `0` when empty |
| `pending_complaints` | `reported + verified + in_progress` | `0` when empty |
| `unassigned_complaints` | `assignment_status IN ('unassigned', 'needs_manual_review')` | `0` when empty |
| `high_critical_complaints` | `civic_issues.severity IN ('high', 'critical')` | Never mixes AI-predicted severity |
| `resolution_rate` | `resolved / (total - rejected) * 100` (2 decimals) | Rejected excluded from denominator; returns `0.0` when denominator is `0` |
| `avg_resolution_time_hours` | `AVG(EXTRACT(EPOCH FROM (resolved_at - created_at)) / 3600)` over `status = 'resolved'`, `resolved_at IS NOT NULL`, `resolved_at >= created_at` | Reopened issues have `resolved_at` cleared until re-resolved; returns `None` when no resolved issues |
| `avg_pending_age_hours` | `AVG(EXTRACT(EPOCH FROM (NOW() - created_at)) / 3600)` over open statuses | `None` when no open issues |
| `overdue_complaints` | `None` | Explicitly not computed because `civic_issues` has no SLA deadline column |

Trend cohorts: `new_complaints` groups by `date_trunc(period, timezone('UTC', created_at))`; `resolved_complaints` groups by `date_trunc(period, timezone('UTC', resolved_at))` within the same filtered issue cohort.

---

## 3. PostGIS Geographic Analytics & Hotspot Detection

1. **Grid Density (`GET /api/v1/analytics/geographic-distribution`)**
   - Uses `ST_SnapToGrid(location::geometry, grid_size_degrees)` (bounded `0.001`–`1.0`, default `0.01°` ≈ 1.1 km near equator).
   - Aggregates total, resolved, pending, high/critical, dominant category, category counts, and severity counts per grid cell.
   - Bounded to `LIMIT 500` cells ordered by complaint density descending.
2. **Hotspot Detection (`GET /api/v1/analytics/hotspots`)**
   - Projects points to `EPSG:3857` (meters) and applies `ST_ClusterDBSCAN(geom_3857, eps_meters, min_points) OVER ()` (bounded `eps_meters`: `50`–`10000`, `min_points`: `2`–`50`).
   - Excludes isolated noise (`cluster_id IS NULL`).
   - Returns cluster centroid (`EPSG:4326`), complaint counts, status/severity breakdown, dominant category, and spread radius (`ST_MaxDistance(ST_Collect(geom_3857), ST_Centroid(ST_Collect(geom_3857)))`).
   - Bounded to `LIMIT 100` clusters.

---

## 4. API Endpoints & RBAC Matrix

All endpoints are rate-limited per authenticated user (`RATE_LIMIT_ANALYTICS_MAX=60` / `60s`) and enforce `ANALYTICS_MAX_DATE_RANGE_DAYS=366`.

| Endpoint | `citizen` | `gov_official` / `dept_admin` | `authority_admin` | `super_admin` / `admin` |
|---|---|---|---|---|
| `GET /api/v1/analytics/overview` | `403` | Dept/membership scope | Authority scope | Platform-wide |
| `GET /api/v1/analytics/trends` | `403` | Dept/membership scope | Authority scope | Platform-wide |
| `GET /api/v1/analytics/categories` | `403` | Dept/membership scope | Authority scope | Platform-wide |
| `GET /api/v1/analytics/severity` | `403` | Dept/membership scope | Authority scope | Platform-wide |
| `GET /api/v1/analytics/departments` | `403` | Scoped depts only (no authority comparison) | Authority depts + own authority row | All depts + all authorities |
| `GET /api/v1/analytics/geographic-distribution` | `403` | Dept/membership scope | Authority scope | Platform-wide |
| `GET /api/v1/analytics/hotspots` | `403` | Dept/membership scope | Authority scope | Platform-wide |
| `GET /api/v1/analytics/citizen/me` | Own issues only | Own personal issues only | Own personal issues only | Own personal issues only |

Passing an explicit `authority_id`, `department_id`, or `jurisdiction_id` outside caller's active verified memberships returns **`403 Forbidden`** (never silently ignored).

---

## 5. Frontend Visualizations

- **Library:** `plotly.js-dist-min` wrapped in a React-19-compatible, lazy-loaded component (`LazyPlotlyChart.tsx` → `PlotlyChart.tsx` using `Plotly.react`, `ResizeObserver`, and `Plotly.purge`).
- **Government Dashboard (`/government/dashboard`):** KPI strip (10 cards), filter bar (date range, period, category, severity, status, reset), New vs Resolved line chart, Status donut chart, Category bar chart, Severity bar chart, Category × Severity heatmap, PostGIS Density / DBSCAN Hotspot Leaflet map (`AnalyticsHotspotMap`), Department Performance horizontal bar chart + table, Authority Comparison table (admins only), and recent assignments.
- **Citizen Dashboard (`/citizen/dashboard`):** Personal KPI strip (5 cards), trend line chart (daily/weekly/monthly), status donut chart, category bar chart, plus recent complaints & notifications.

---

## 6. Performance Notes & Known Limitations

- **Existing indexes reused:** B-tree indexes on `citizen_id`, `category_id`, `severity`, `status`, `created_at`, `authority_id`, `department_id`, `assignment_status`, and GiST index `idx_civic_issues_location_gist` on `location`. No extra table or migration was needed.
- **EPSG:3857 distortion:** `ST_ClusterDBSCAN` uses Web Mercator meters for fast, clean server-side distance clustering; at extreme high latitudes distance distortion increases slightly (minimal across typical municipal latitudes like India).
- **Bundle size:** `plotly.js-dist-min` is lazy-loaded in a dedicated chunk (`PlotlyChart-*.js`, ~1.45 MB gzipped) so initial page loads and login routes remain unaffected.
- **Empty database:** All endpoints and charts render zero counts and clear empty states with zero fabricated records.
- **Overdue SLA counts:** Not computed (`null`) because `civic_issues` has no SLA deadline column.
