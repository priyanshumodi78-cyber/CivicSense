# CivicSense — REST API Specification

> **Status:** Phase 6 Production Readiness complete alongside Phases 2–5 (`0004_ai_predictions`).
> **Base URL (local dev):** `http://localhost:8000`
> **API Prefix:** `/api/v1`
> **Interactive OpenAPI Docs:** `http://localhost:8000/docs`

## 1. Conventions

- **Standard Error Envelope:**
  ```json
  {
    "error": {
      "code": "RESOURCE_NOT_FOUND",
      "message": "Civic issue not found.",
      "details": null
    }
  }
  ```
- **Pagination Envelope:** (`?page=1&page_size=20`, max `page_size=100`)
  ```json
  {
    "items": [],
    "total": 0,
    "page": 1,
    "page_size": 20,
    "total_pages": 0
  }
  ```
- **Timestamps:** ISO-8601 UTC strings.

---

## 2. Authentication & Security Flow

1. **Register (`POST /api/v1/auth/register`):** Always creates a `citizen` account with an Argon2id password hash (`$argon2id$...`). Email is normalized to lowercase. Duplicate email returns `409 Conflict`.
2. **Login (`POST /api/v1/auth/login`):**
   - Verifies credentials using generic error messaging (`"Invalid email or password."`) to prevent account enumeration.
   - Returns a short-lived signed **access JWT** (`15 min` default) in JSON body (`Authorization: Bearer <token>` — keep in memory on the client, never in `localStorage`).
   - Sets an `HttpOnly`, `SameSite=Lax` (configurable), `Secure` (production HTTPS) refresh cookie (`civicsense_refresh`, scoped to `/api/v1/auth`). Stores **only its SHA-256 hash** in `refresh_tokens`.
   - Sets a non-HttpOnly double-submit CSRF cookie (`civicsense_csrf`).
3. **Refresh (`POST /api/v1/auth/refresh`):**
   - Requires the `civicsense_refresh` cookie **and** a matching `X-CSRF-Token` header (compared via `secrets.compare_digest`).
   - Atomically revokes the old refresh token and issues a new access JWT, refresh cookie, and CSRF cookie.
   - Replaying a revoked refresh token revokes all remaining active tokens for that user.
4. **Logout (`POST /api/v1/auth/logout`):**
   - Requires matching `civicsense_csrf` cookie and `X-CSRF-Token` header.
   - Revokes the current refresh token in the database and clears both cookies.

---

## 3. System Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Backward-compatible liveness check returning service name and environment. |
| `GET` | `/health/live` | Public | Container process liveness check (`{"status": "alive"}`, zero dependency calls). |
| `GET` | `/health/ready` | Public | Readiness check for PostgreSQL, PostGIS, and optional Redis (`200` / `503`, no credentials or URLs exposed). |

---

## 4. Authentication Endpoints (`/api/v1/auth`)

| Method | Endpoint | Auth | Status | Description |
|---|---|---|---|---|
| `POST` | `/api/v1/auth/register` | Public | `201` | Register a new citizen account. |
| `POST` | `/api/v1/auth/login` | Public | `200` | Authenticate, return access JWT, set `HttpOnly` refresh & CSRF cookies. |
| `POST` | `/api/v1/auth/refresh` | Cookie + CSRF | `200` | Rotate refresh cookie and return a new access JWT. |
| `POST` | `/api/v1/auth/logout` | Cookie + CSRF | `200` | Revoke refresh token and clear cookies. |
| `GET` | `/api/v1/auth/me` | Bearer JWT | `200` | Return authenticated user profile (never includes `hashed_password`). |

### Example: `POST /api/v1/auth/register`
```json
{
  "full_name": "Riya Sharma",
  "email": "riya@example.com",
  "password": "StrongPassword123",
  "phone_number": "+919999988888"
}
```
Response (`201 Created`):
```json
{
  "id": "b6d9f48e-8a3b-4c4e-9d1e-0c5a5708f231",
  "full_name": "Riya Sharma",
  "email": "riya@example.com",
  "phone_number": "+919999988888",
  "role": "citizen",
  "is_active": true,
  "is_verified": false,
  "created_at": "2026-12-27T08:00:00Z",
  "updated_at": "2026-12-27T08:00:00Z"
}
```

### Example: `POST /api/v1/auth/login`
```json
{
  "email": "riya@example.com",
  "password": "StrongPassword123"
}
```
Response (`200 OK`, plus `Set-Cookie` for `civicsense_refresh` and `civicsense_csrf`):
```json
{
  "access_token": "<short-lived-jwt>",
  "token_type": "bearer",
  "expires_in": 900,
  "user": { "...": "UserResponse" }
}
```

---

## 5. Civic Issue Endpoints (`/api/v1/issues`)

### Authorization Rules
- All `/api/v1/issues/*` endpoints require a valid Bearer access JWT.
- **Citizens:** Can submit issues, view/filter/nearby-search **only their own issues**, and edit metadata (`category_id`, `title`, `description`, `address`, `image_url`, `severity`) **only while `status == 'reported'`**. Citizens receive `403 Forbidden` when trying to access another citizen's issue or change any `status`.
- **Admins:** Can view/filter/nearby-search **all issues**, edit metadata, and execute allowed status transitions with optional `remarks`.

### Allowed Status Transitions (Admin Only)
- `reported` → `verified` | `rejected`
- `verified` → `in_progress` | `rejected`
- `in_progress` → `resolved` | `rejected`
- `resolved` → `in_progress` (reopen; clears `resolved_at`)
- `rejected` → *(terminal state)*

Every transition updates `civic_issues.status` (and `resolved_at`) and inserts an `issue_status_history` row in a single database transaction.

### Endpoints

| Method | Endpoint | Auth | Status | Description |
|---|---|---|---|---|
| `POST` | `/api/v1/issues/` | Auth | `201` | Submit a civic issue (`latitude`, `longitude`, `category_id`, etc.) and record initial `reported` history. |
| `GET` | `/api/v1/issues/` | Auth | `200` | Paginated list filtered by `category_id`, `severity`, `status` (RBAC-scoped). |
| `GET` | `/api/v1/issues/nearby` | Auth | `200` | PostGIS `ST_DWithin` + `ST_Distance` query (`latitude`, `longitude`, `radius` in meters `0 < r <= 50000`, `limit <= 100`), nearest first. |
| `GET` | `/api/v1/issues/my` | Auth | `200` | Paginated list of issues created by the authenticated user. |
| `GET` | `/api/v1/issues/{issue_id}` | Owner / Admin | `200` | Issue details with chronological `status_history`. |
| `PATCH` | `/api/v1/issues/{issue_id}` | Owner (metadata while `reported`) / Admin | `200` | Partial update and/or admin status transition with `remarks`. |

### Example: `POST /api/v1/issues/`
```json
{
  "category_id": 1,
  "title": "Deep pothole near bus stop",
  "description": "Large pothole causing traffic slowdown near the junction.",
  "latitude": 12.9716,
  "longitude": 77.5946,
  "address": "MG Road, Bengaluru",
  "severity": "high"
}
```
Response (`201 Created`):
```json
{
  "id": "c7a62583-94b1-4a94-b5fb-a5df79e90944",
  "citizen_id": "b6d9f48e-8a3b-4c4e-9d1e-0c5a5708f231",
  "category_id": 1,
  "category_name": "Pothole",
  "title": "Deep pothole near bus stop",
  "description": "Large pothole causing traffic slowdown near the junction.",
  "image_url": null,
  "latitude": 12.9716,
  "longitude": 77.5946,
  "address": "MG Road, Bengaluru",
  "severity": "high",
  "status": "reported",
  "ai_confidence": null,
  "created_at": "2026-12-27T08:05:00Z",
  "updated_at": "2026-12-27T08:05:00Z",
  "resolved_at": null,
  "status_history": [
    {
      "id": "2c8d85ef-04bc-4cb3-bc8d-e2824628c1c1",
      "issue_id": "c7a62583-94b1-4a94-b5fb-a5df79e90944",
      "old_status": null,
      "new_status": "reported",
      "changed_by": "b6d9f48e-8a3b-4c4e-9d1e-0c5a5708f231",
      "remarks": "Issue reported by citizen.",
      "created_at": "2026-12-27T08:05:00Z"
    }
  ]
}
```

### Example: `GET /api/v1/issues/nearby?latitude=12.9716&longitude=77.5946&radius=2000`
Returns `list[NearbyIssueResponse]` — same shape as `IssueResponse` plus `"distance_meters": 222.39`, ordered nearest first.

### Example: `PATCH /api/v1/issues/{issue_id}` (Admin Status Transition)
```json
{
  "status": "verified",
  "remarks": "Confirmed by field inspector."
}
```

---

## 6. Government Official Portal Endpoints (`/api/v1/government`)

All `/api/v1/government/*` endpoints require a verified government portal account (`government_official`, `department_admin`, `authority_admin`, `super_admin`, or backward-compatible `admin`) and enforce strict authority/department membership scoping.

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `GET` | `/api/v1/government/authorities` | Gov (scoped) | List authorities accessible to caller (`super_admin`/`admin`: all). |
| `GET` | `/api/v1/government/authorities/{authority_id}` | Gov (scoped) | Get authority details. |
| `POST` | `/api/v1/government/authorities` | Platform Admin | Create a configurable government authority (supports `parent_authority_id`). |
| `PATCH` | `/api/v1/government/authorities/{authority_id}` | Platform Admin | Update authority details or hierarchy (cycle-checked). |
| `GET` | `/api/v1/government/authorities/{authority_id}/jurisdictions` | Gov (scoped) | List PostGIS jurisdictions for an authority as GeoJSON. |
| `POST` | `/api/v1/government/jurisdictions` | Platform Admin | Create a validated `Polygon`/`MultiPolygon` (EPSG:4326) jurisdiction (`ST_IsValid`). |
| `GET` | `/api/v1/government/departments` | Gov (scoped) | List departments (optional `?authority_id=`). |
| `POST` | `/api/v1/government/departments` | Authority/Platform Admin | Create a department inside an authority. |
| `PATCH` | `/api/v1/government/departments/{department_id}` | Authority/Platform Admin | Update a department. |
| `GET` | `/api/v1/government/authorities/{authority_id}/mappings` | Gov (scoped) | List category-to-department routing mappings for an authority. |
| `POST` | `/api/v1/government/mappings` | Authority/Platform Admin | Upsert a category-to-department mapping for an authority. |
| `POST` | `/api/v1/government/officials/accounts` | Platform Admin | Create a government portal user account (with optional `employee_id`). |
| `GET` | `/api/v1/government/officials` | Gov (scoped) | List official memberships belonging to authorized authorities. |
| `POST` | `/api/v1/government/officials` | Authority/Platform Admin | Create an official authority/department membership. |
| `PATCH` | `/api/v1/government/officials/{membership_id}` | Authority/Platform Admin | Verify, update, or deactivate an official membership. |
| `GET` | `/api/v1/government/assignments` | Gov (scoped) | List complaints assigned to caller's active verified authority/department scope. |
| `POST` | `/api/v1/government/assignments` | Dept/Authority/Platform Admin | Manually assign a complaint to an authority, department, or verified official. |
| `PATCH` | `/api/v1/government/assignments/{assignment_id}` | Gov Admin (scoped) | Update an assignment (creates an immutable history row). |
| `POST` | `/api/v1/government/assignments/{issue_id}/reassign` | Dept/Authority/Platform Admin | Reassign complaint (emits citizen & authority/official notifications). |

---

## 7. In-App Notification Endpoints (`/api/v1/notifications`)

No external email/SMS is sent in this phase.

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `GET` | `/api/v1/notifications` | Auth | List caller's notifications (`?unread_only=true&limit=50`). |
| `PATCH` | `/api/v1/notifications/{notification_id}/read` | Auth (owner) | Mark a single notification as read. |
| `PATCH` | `/api/v1/notifications/read-all` | Auth | Mark all unread notifications for the caller as read. |

---

## 8. Role-Aware Dual Portal Login

`POST /api/v1/auth/login` accepts an optional `portal` field (`"citizen"` or `"government"`):
- `portal: "citizen"` rejects government roles with a generic `401`.
- `portal: "government"` rejects citizens and unverified officials with a generic `401`.
- `UserResponse` never exposes `hashed_password` or `employee_id`.
- `IssueResponse` exposes sanitized `assigned_authority`, `assigned_department`, and `assignment_status`, and filters out `is_internal=True` status history entries for citizens.

---

## 9. Phase 3 / 3.2 Security & Integration Endpoints

| Method | Endpoint | Auth | Rate Limit | Description |
|---|---|---|---|---|
| `GET` | `/api/v1/categories` | Public | — | List seeded civic issue categories (`?include_inactive=false`). |
| `POST` | `/api/v1/uploads/images` | Auth | Per-user (`RATE_LIMIT_UPLOAD_MAX` / window) | Magic-byte validated image upload (`JPEG`/`PNG`/`WebP`, size capped, UUID filename, `uploaded_images` ownership record). |
| `GET` | `/api/v1/uploads/images/{filename}` | **Auth (owner / uploader / duty official / platform admin)** | — | Authenticated retrieval with `X-Content-Type-Options: nosniff` and `Cache-Control: private, max-age=300`. Returns `401` unauthenticated, `403` unauthorized, `404` invalid/missing. |
| `GET` | `/api/v1/government/assignments/issue/{issue_id}/history` | Gov (scoped) | — | Return immutable assignment history for an issue within caller's authorized scope. |

### Duplicate-Submission Protection (`Idempotency-Key`)
- `POST /api/v1/issues/` accepts an optional `Idempotency-Key` header (max 128 chars).
- Same user + same key + same payload (within `IDEMPOTENCY_TTL_HOURS`, default `24h`) replays the original response with header `X-Idempotent-Replay: true` without creating a duplicate row.
- Same user + same key + different payload returns **`409 Conflict`**.
- Concurrent requests with identical keys are serialized safely via the database `UNIQUE (user_id, key)` constraint.

### Configurable Rate Limits (HTTP `429` + `Retry-After`)
Controlled via `backend/.env`:
- `RATE_LIMIT_ENABLED` (default `true`)
- `TRUSTED_PROXY_IPS` (default `[]`; `X-Forwarded-For` is ignored unless immediate peer IP is listed)
- `POST /api/v1/auth/register`: `5 / 300s` per IP
- `POST /api/v1/auth/login`: `10 / 60s` per IP
- `POST /api/v1/auth/refresh`: `30 / 60s` per IP
- `POST /api/v1/issues/`: `15 / 60s` per user
- `POST /api/v1/uploads/images`: `20 / 60s` per user
- `PATCH /api/v1/notifications/*`: `60 / 60s` per user

### Personal Complaints for Government Officials
- Government officials may submit, list (`/api/v1/issues/my`), and track their own personal civic complaints.
- Viewing or editing a personal complaint **without** active duty scope over that issue enforces strict citizen rules: officials cannot change `status`, cannot add `is_internal=True` remarks, and cannot read internal remarks placed by other administrators.

---

## 10. Phase 4 Hybrid AI/ML Endpoints (`/api/v1/ml`)

> **Important:** Until verified datasets are trained and deployed inside `ML_MODEL_DIR`, Vision returns `status: "unavailable"`, `mode: "development_baseline"`, `category: null` (validation still runs); NLP uses a transparent keyword/phrase baseline (`dev-nlp-keyword-baseline-v0.1`); Severity uses a provisional heuristic (`dev-severity-heuristic-v0.1`). AI predictions **never** overwrite `civic_issues` columns.

| Method | Endpoint | Auth | Rate Limit | Description |
|---|---|---|---|---|
| `GET` | `/api/v1/ml/health` | Public | — | Path-free readiness info (`ml_enabled`, `dev_baseline_enabled`, `auto_predict_on_create`, component modes/versions). |
| `GET` | `/api/v1/ml/models` | Government / Admin | — | Truthful metadata for `vision`, `nlp`, and `severity` components (no filesystem paths). |
| `POST` | `/api/v1/ml/predict/{issue_id}` | Owner / Duty Official / Admin | Per-user (`RATE_LIMIT_ML_PREDICT_MAX` / window) | Trigger or retry hybrid prediction; creates a new row with `is_latest: true` while preserving historical predictions. Returns `201`. |
| `GET` | `/api/v1/ml/predictions/{issue_id}` | Owner / Duty Official / Admin | — | Latest + historical predictions. **Sanitized for citizens** (`image_prediction`, `text_prediction`, `error_message`, `review_notes`, `reviewed_by`, `reviewed_category`, `reviewed_severity`, and `review_logs` are omitted/empty). |
| `POST` | `/api/v1/ml/predictions/{prediction_id}/review` | Duty Official / Platform Admin | — | Record `accepted` \| `corrected` \| `rejected` decision and append immutable `prediction_review_logs` row. `corrected` requires `reviewed_category_id` or `reviewed_severity` (`400` otherwise). Original AI output remains immutable. |

See [ML Architecture](ml-architecture.md), [ML Training Guide](ml-training-guide.md), and [ML Model Limitations](ml-model-limitations.md).

---

## 11. Phase 5 Analytics & Intelligence Endpoints (`/api/v1/analytics`)

All endpoints enforce per-user rate limiting (`RATE_LIMIT_ANALYTICS_MAX=60` / `60s`), validate date ranges (`start_date <= end_date`, max `ANALYTICS_MAX_DATE_RANGE_DAYS=366`), and strictly scope results using PostgreSQL/PostGIS aggregations.

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/analytics/overview` | Gov (scoped) | KPIs: total, reported, verified, in-progress, resolved, rejected, pending, unassigned, high/critical, resolution rate, avg resolution & pending age hours. |
| `GET` | `/api/v1/analytics/trends` | Gov (scoped) | Daily/weekly/monthly (`?aggregation_period=day\|week\|month`) new vs resolved complaints (UTC). |
| `GET` | `/api/v1/analytics/categories` | Gov (scoped) | Counts and percentages across all 7 categories (including zeros). |
| `GET` | `/api/v1/analytics/severity` | Gov (scoped) | Severity distribution + category-vs-severity matrix (never mixes AI-predicted severity). |
| `GET` | `/api/v1/analytics/departments` | Gov (scoped) | Department performance (`overdue_complaints: null` — no SLA field) + `authority_comparison` for authority/platform admins. |
| `GET` | `/api/v1/analytics/geographic-distribution` | Gov (scoped) | PostGIS `ST_SnapToGrid` cell density (`?grid_size_degrees=0.01`, bounded 500 cells). |
| `GET` | `/api/v1/analytics/hotspots` | Gov (scoped) | PostGIS `ST_ClusterDBSCAN` clustering in EPSG:3857 meters (`?eps_meters=500&min_points=2`, bounded 100 clusters). |
| `GET` | `/api/v1/analytics/citizen/me` | Auth | Strictly personal analytics for the authenticated user (`total`, `pending`, `in_progress`, `resolved`, `rejected`, `resolution_rate`, trends, categories, statuses). |

See [Analytics & Visualization Architecture](analytics-architecture.md).

---

## 12. Planned Future Phases (Not Yet Implemented)
- Verified real-world dataset collection, reproducible model training, and confidence calibration
- Cloud object storage adapter for `ImageStorageBackend` (S3/GCS/MinIO)
