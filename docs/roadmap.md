# CivicSense — Development Roadmap

Each phase ends with verification and review before advancing to the next phase. No timeline promises or fabricated ML targets are included.

## Phase 0: Architecture & Repository Foundation *(Completed)*
- [x] Inspect empty workspace.
- [x] Establish strictly separated `frontend/`, `backend/`, and `docs/` directory layout.
- [x] Document system architecture, PostgreSQL schema, REST API specification, and roadmap.
- [x] Configure `.env.example` templates, `.gitignore`, and categorized `backend/requirements.txt`.
- [x] Add minimal FastAPI scaffold (`app/core/config.py`, `app/database/session.py`, `app/main.py` `/health` endpoint).
- [x] **Gate:** User review & approval of architecture and open decisions.

## Phase 1: Local Tooling & Frontend/Backend Skeleton *(Completed)*
- [x] Update documentation for approved decisions (JWT + HttpOnly refresh cookie + CSRF, UUID/SMALLSERIAL PKs, TypeScript, PostGIS, Docker Compose).
- [x] Initialize React + Vite + TypeScript + Tailwind CSS project inside `frontend/`.
- [x] Set up frontend routing, initial application layout shell, and reusable Axios API client (`VITE_API_BASE_URL`, cookies, CSRF header).
- [x] Set up Docker Compose for PostgreSQL + PostGIS using env-driven credentials.
- [x] Initialize Alembic inside `backend/` wired to SQLAlchemy `Base.metadata`, `settings.DATABASE_URL`, and PostGIS table filtering.
- [x] Verify frontend, backend, and database configuration independently.
- [x] **Gate:** User review & approval before Phase 2.

## Phase 2: Database Schema & Core Backend APIs *(Completed)*
- [x] Implement SQLAlchemy 2.0 + GeoAlchemy2 ORM models: `users`, `issue_categories`, `civic_issues` (PostGIS `GEOGRAPHY(POINT, 4326)` + GiST index), `issue_status_history`, `refresh_tokens`.
- [x] Create and verify Alembic initial migration `0001_initial_phase2` (enabling `pgcrypto` + `postgis`, upgrade/downgrade verified on isolated test DB, zero drift on dev DB via `alembic check`).
- [x] Seed the 7 predefined `issue_categories` idempotently.
- [x] Implement Argon2id password hashing, short-lived access JWT, `HttpOnly` refresh cookie rotation with reuse detection, and double-submit CSRF protection (`/api/v1/auth/*`).
- [x] Implement civic issue APIs (`/api/v1/issues/`), PostGIS nearby spatial search (`/nearby`), RBAC enforcement, and transactional status-transition state machine with audit history.
- [x] Write and pass 25 pytest tests against an isolated PostgreSQL + PostGIS test database (`civicsense_test_db`).

### Phase 2 Enhancement: Dual Portal & Government Complaint Routing *(Completed)*
- [x] Extend `User` roles (`citizen`, `government_official`, `department_admin`, `authority_admin`, `super_admin`, retaining `admin` compatibility) with verification & `employee_id` fields (never exposed publicly).
- [x] Add `government_authorities`, PostGIS `jurisdictions` (`MULTIPOLYGON`, SRID 4326, GiST index), `government_departments`, `government_official_assignments`, `category_department_mappings`, `issue_assignments`, and `notifications`.
- [x] Apply reversible Alembic migration `0002_dual_portal_routing` and verify zero schema drift with `alembic check`.
- [x] Implement boundary-inclusive `ST_Covers` auto-routing with overlap resolution (priority -> hierarchy depth -> area) and safe `unassigned`/`needs_manual_review` fallbacks.
- [x] Implement `/api/v1/government/*`, `/api/v1/notifications/*`, role-aware login, citizen response sanitization (`is_internal` filtering), and in-app notifications.
- [x] Pass full pytest suite (29 tests) on isolated `civicsense_test_db`.
- [x] **Gate:** User review & approval before Phase 3.

## Phase 3: Dual-Portal Frontend & API Integration *(Completed)*
- [x] Add minimal backend endpoints: `GET /api/v1/categories`, secure `POST/GET /api/v1/uploads/images` (magic-byte check, server-side UUID filenames, modular `ImageStorageBackend`), and `GET /api/v1/government/assignments/issue/{issue_id}/history`.
- [x] Build centralized Axios client (`src/api/client.ts`) with in-memory JWT, `HttpOnly` cookie support, single-flight silent refresh rotation, and double-submit `X-CSRF-Token` header.
- [x] Implement Citizen Portal (`/citizen/*`) and Government Official Portal (`/government/*`, no public registration) with strict protected-route separation.
- [x] Integrate Leaflet + OpenStreetMap location picker (with geolocation permission) and read-only issue/queue maps.
- [x] Integrate in-app notifications, read/unread state, confirmation dialogs for status changes, loading skeletons, empty states, and toast notifications.
- [x] Verify frontend (`typecheck`, `build`, `lint` — 0 errors) and backend (`33 passed` in pytest, zero Alembic drift).

### Phase 3.2: Security Hardening & End-to-End Validation *(Completed)*
- [x] Forward Alembic migration `0003_security_hardening` adding `uploaded_images` and `idempotency_keys` (existing data preserved).
- [x] Switch `GET /api/v1/uploads/images/{filename}` to authenticated, ownership/duty-scoped retrieval (`SafeImage.tsx` fetches blobs via Axios with in-memory JWT; zero tokens in URLs).
- [x] Add DB-backed `Idempotency-Key` protection (replay, `409` conflict, TTL expiry, concurrency safety) and wire frontend retry-key preservation.
- [x] Add env-driven in-memory sliding-window rate limiting (`429` + `Retry-After`) with trusted-proxy `X-Forwarded-For` protection (Redis optional for multi-instance scale).
- [x] Allow government officials to file/track personal complaints (`/government/my-reports`, `/government/report`) while strictly isolating them from duty privileges and internal notes.
- [x] Verify 44 passing backend pytest tests, zero Alembic drift, and clean frontend `typecheck`/`lint`/`build`.
- [ ] **Gate:** User manual browser checklist (Chrome remote debugging unavailable locally) & approval for next phase.

## Phase 4: Hybrid AI/ML Development *(Completed — Development Baseline Mode)*
- [x] Implement decoupled `backend/app/ml/` modules: Vision (PyTorch MobileNetV3-Small / ResNet18 + Pillow validation), NLP (Scikit-learn TF-IDF + Unicode/Devanagari-safe keyword dev baseline), Severity (provisional heuristic + trainer template), Hybrid reconciliation engine, safe artifact registry, and honest evaluation metrics.
- [x] Add forward-only Alembic migration `0004_ai_predictions` (`issue_predictions`, `prediction_review_logs`) preserving historical predictions and immutable human-review audit logs.
- [x] Expose RBAC-scoped `/api/v1/ml/*` endpoints (`health`, `models`, `predict`, `predictions`, `review`) with per-user rate limiting and citizen response sanitization.
- [x] Wire non-blocking `BackgroundTasks` auto-prediction on complaint creation (never blocks or fails submissions).
- [x] Integrate `AIPredictionCard` into Citizen Portal (sanitized suggestion) and Government Portal (modality breakdown + accept/corrected/rejected human review UI).
- [x] Document architecture, training pipeline, and model limitations (`docs/ml-architecture.md`, `docs/ml-training-guide.md`, `docs/ml-model-limitations.md`).
- [ ] **Next Gate:** Acquire properly licensed real-world datasets and run offline training + calibration (see Phase 7 below).

## Phase 5: Analytics, Data Visualization & Intelligence Dashboard *(Completed)*
- [x] Build modular SQL/PostGIS analytics engine (`backend/app/analytics/`: `metrics.py`, `queries.py`, `aggregations.py`, `geographic.py`, `service.py`) reusing existing indexes (no migration needed).
- [x] Implement 8 RBAC-scoped `/api/v1/analytics/*` endpoints (`overview`, `trends`, `categories`, `severity`, `departments`, `geographic-distribution`, `hotspots`, `citizen/me`) with date-range validation and rate limiting.
- [x] Add lazy-loaded Plotly wrapper (`plotly.js-dist-min`, React-19 safe) and PostGIS `AnalyticsHotspotMap` (density grid + DBSCAN hotspots).
- [x] Upgrade Government Dashboard (`/government/dashboard`) and Citizen Dashboard (`/citizen/dashboard`) with interactive charts, filters, and honest empty states.
- [x] Verify **59 passing backend tests** (`test_phase5_analytics.py` + all prior suites), zero Alembic drift, and clean frontend `typecheck`/`lint`/`build`.
- [x] Document KPI definitions, PostGIS clustering, RBAC, and limitations in `docs/analytics-architecture.md`.

## Phase 6: Production Readiness, Deployment & Final Integration *(Completed — Deployment-Ready, Not Deployed)*
- [x] Fail-fast production config validation (`ENVIRONMENT`, `DEBUG=false`, strong `JWT_SECRET_KEY`, `https://` `CORS_ORIGINS`, `REFRESH_COOKIE_SECURE=true`).
- [x] Structured logging (JSON/text) with `X-Request-ID` correlation IDs, `MAX_REQUEST_BODY_BYTES` (`413`), and HTTP security headers middleware.
- [x] SQLAlchemy QueuePool configuration, graceful shutdown (`dispose_engine()`), and `GET /health/live` + `GET /health/ready` endpoints.
- [x] Shared atomic Redis sliding-window Lua rate limiter (`RATE_LIMIT_BACKEND=redis`) with fail-closed outage policy on security-sensitive scopes (memory default retained for local dev).
- [x] Safe orphan image cleanup service/CLI (`dry_run=True` default, reference checks, strict path guard).
- [x] Frontend `ErrorBoundary`, production `Dockerfile`s (`backend/`, `frontend/` + `nginx.conf`), `docker-compose.prod.yml`, `.dockerignore`, and GitHub Actions CI (`.github/workflows/ci.yml`).
- [x] Verified **65 passing backend tests**, zero Alembic drift (`0004_ai_predictions`), and clean frontend `typecheck`/`lint`/`build`.
- [x] Full ops documentation: `production-configuration.md`, `deployment-guide.md`, `backup-recovery.md`, `monitoring-guide.md`, `security-review.md`, `e2e-testing-guide.md`.
- [ ] **Remaining Before Public Launch:** Run interactive browser E2E, swap local upload dir to cloud object storage, provision TLS + HA Postgres/Redis, and train/evaluate ML models on real licensed datasets.

## Phase 7: Machine Learning Pipeline (Real Data Only)
- [ ] Curate and audit properly licensed real-world datasets covering the 5 civic issue classes; document provenance, class distribution, and known biases.
- [ ] Establish clean train/validation/test splits (preventing near-duplicate/location leakage).
- [ ] Train baseline models (e.g., Scikit-learn baseline on extracted features; transfer-learned PyTorch vision model such as MobileNet/ResNet/EfficientNet).
- [ ] Evaluate honestly with per-class precision, recall, F1, confusion matrix, and probability calibration.
- [ ] Package versioned artifacts + preprocessing config and wire `backend/app/ml/` inference wrapper into `/api/v1/ml/classify` and optional complaint auto-suggestion.
- [ ] Monitor real-world `ml-agreement` rate (predicted vs. verified category).

## Phase 8: Hardening, Testing & Deployment Preparation
- [ ] Complete end-to-end backend/frontend test coverage and CI checks.
- [ ] Security audit: upload sanitization, rate limiting, CORS, secrets management, dependency scanning.
- [ ] Prepare production containerization, object storage migration (S3-compatible), backup strategy, and deployment runbooks (only upon explicit approval).
