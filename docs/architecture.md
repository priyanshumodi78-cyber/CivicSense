# CivicSense — System Architecture

> **Status:** Phase 6 Production Readiness & Final Integration complete (deployment-ready, **not** yet deployed; `alembic` revision **`0004_ai_predictions`**).

## 1. Architectural Principles

1. **Modular Monolith First:** The backend runs as a single, cleanly layered FastAPI service (no unnecessary microservices). Modules are isolated behind explicit interfaces so subsystems can be extracted later only if real load demands it.
2. **Strict Frontend / Backend Separation:** `frontend/` (React + Vite + TypeScript + Tailwind CSS) and `backend/` (FastAPI + SQLAlchemy + GeoAlchemy2 + PostgreSQL/PostGIS) are independent runnable/deployable units communicating exclusively over versioned HTTP/JSON REST APIs (`/api/v1`). No server-side template rendering or shared runtime code.
3. **Separated ML Layer:** Machine learning preprocessing, model loading, and inference live inside `backend/app/ml/` behind a narrow service interface — decoupled from FastAPI route handlers and HTTP schemas.
4. **Configuration via Environment:** All secrets, database URLs, cookie flags, CORS origins, CSRF settings, storage settings, and ML model paths are injected via environment variables. No credentials are hardcoded in source control.
5. **Honest ML Lifecycle:** Model inference is treated as an explicit, versioned, auditable service. No accuracy metrics, training curves, or datasets are fabricated; evaluation artifacts will only be recorded after real data curation and reproducible training runs.
6. **Auditability & Spatial Integrity:** Complaint status transitions are append-only in `complaint_status_history`. Geographic coordinates use PostGIS (`GEOGRAPHY(Point, 4326)`) from day one with GIST indexing. Media files are stored outside PostgreSQL (local volume in dev; S3-compatible object storage in production) with only object keys/URLs persisted in the database.

---

## 2. High-Level System Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend (React + Vite + TS + Tailwind)"]
        UI["Pages & Components"]
        Map["Leaflet + OpenStreetMap"]
        Charts["Plotly Analytics"]
        APIClient["Typed API Client (JWT + Cookies + CSRF)"]
        UI --> Map
        UI --> Charts
        UI --> APIClient
    end

    subgraph API["Backend (FastAPI Modular Monolith - /api/v1)"]
        Router["api/v1/endpoints"]
        Core["core/ (Config, JWT, CSRF, Logging)"]
        Services["services/ (Domain Logic)"]
        Schemas["schemas/ (Pydantic DTOs)"]
        ML["ml/ (Decoupled Inference Wrapper)"]
        Models["models/ (SQLAlchemy + GeoAlchemy2)"]
        DBLayer["database/ (Engine & Sessions)"]

        Router --> Schemas
        Router --> Core
        Router --> Services
        Services --> Models
        Services --> ML
        Models --> DBLayer
    end

    subgraph Infra["Data & Storage"]
        PG[("PostgreSQL + PostGIS (Docker)")]
        ObjStore[("Object Storage / Local Media")]
        ModelArtifacts[("Versioned ML Weights")]
    end

    APIClient -- "REST / JSON + Multipart (HTTPS + Bearer + HttpOnly Cookie)" --> Router
    DBLayer -- "SQLAlchemy + GeoAlchemy2 + Alembic" --> PG
    Services -- "Image Upload / Signed URLs" --> ObjStore
    ML -. "Lazy Load (Future Phase)" .-> ModelArtifacts
```

---

## 3. Repository Structure & Responsibilities

```text
Civicsense/
├── docker-compose.yml          # Local PostgreSQL + PostGIS container
├── .env.example                # Root Docker Compose env template (never committed as .env)
├── frontend/                   # Independent React + Vite + TypeScript + Tailwind SPA
│   ├── .env.example            # Public client-side env variables (VITE_*)
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── src/
│       ├── api/                # Typed Axios client (Bearer + cookies + CSRF)
│       ├── assets/             # Static images, icons, brand assets
│       ├── components/
│       │   ├── common/         # Reusable buttons, modals, inputs, badges
│       │   ├── layout/         # Navbar, sidebar, footer, AppLayout shell
│       │   ├── map/            # Leaflet map viewer, pin picker, clustering
│       │   └── charts/         # Plotly wrappers for trends and breakdowns
│       ├── context/            # Auth and global UI state providers
│       ├── hooks/              # Custom hooks (geolocation, pagination, queries)
│       ├── pages/              # Route-level views (citizen & admin portals)
│       ├── routes/             # Router definitions & role-based protection
│       ├── types/              # Shared TypeScript API contracts
│       └── utils/              # Formatters, validators, constants
│
├── backend/                    # Independent FastAPI modular monolith
│   ├── .env.example            # Server env template (never committed as .env)
│   ├── alembic.ini             # Alembic migration config
│   ├── alembic/                # Migration environment & version scripts
│   ├── requirements.txt        # Categorized Python dependencies
│   ├── app/
│   │   ├── main.py             # FastAPI app factory, CORS, health endpoint
│   │   ├── api/
│   │   │   └── v1/
│   │   │       └── endpoints/  # Versioned HTTP routers (auth, complaints, admin, ml, analytics)
│   │   ├── core/               # Settings (Pydantic), JWT/cookies/CSRF, exceptions, logging
│   │   ├── models/             # SQLAlchemy 2.0 + GeoAlchemy2 ORM definitions
│   │   ├── schemas/            # Pydantic request/response DTOs
│   │   ├── services/           # Business workflows, storage, status state machine
│   │   ├── ml/                 # Decoupled ML preprocessing, adapters & model registry
│   │   └── database/           # Engine, SessionLocal, declarative Base, DB dependency
│   └── tests/                  # Pytest unit, integration, and API tests
│
├── docs/                       # Architecture, DB schema, API spec, roadmap
├── .gitignore                  # Protects secrets, venvs, node_modules, artifacts
└── README.md                   # Project overview & quick start
```

> **Note:** `backend/alembic/` and `alembic.ini` are initialized in Phase 1 and wired to SQLAlchemy `Base.metadata` (ignoring PostGIS system tables such as `spatial_ref_sys`). ORM models and the first migration are added in Phase 2.

---

## 4. Core Request Flows

### 4.1 Citizen Issue Reporting Flow

```mermaid
sequenceDiagram
    actor Citizen
    participant FE as React Frontend
    participant API as FastAPI (/api/v1)
    participant ML as ML Service (Optional/Future)
    participant Store as Media Storage
    participant DB as PostgreSQL

    Citizen->>FE: Select photo, pin location on map, add description
    FE->>API: POST /api/v1/complaints (multipart/form-data + JWT)
    API->>API: Validate JWT, file type/size, coordinates, input schema
    API->>Store: Upload image & generate storage key
    opt ML model enabled & loaded
        API->>ML: Predict category + confidence + model_version
        ML-->>API: Suggestion (non-blocking fallback if unavailable)
    end
    API->>DB: Insert issue_locations, complaints, initial complaint_status_history (single transaction)
    DB-->>API: Persisted complaint + reference_code
    API-->>FE: 201 Created (ComplaintResponse)
    FE-->>Citizen: Confirmation + tracking code + map marker
```

### 4.2 Complaint Status Lifecycle (State Machine)

Valid transitions are enforced in the service layer (not solely on the client):

```mermaid
stateDiagram-v2
    [*] --> submitted
    submitted --> under_review
    submitted --> rejected
    under_review --> in_progress
    under_review --> rejected
    in_progress --> resolved
    in_progress --> rejected
    resolved --> closed
    resolved --> in_progress: Reopened
    rejected --> [*]
    closed --> [*]
```

Every transition atomically updates `complaints.current_status` (and `resolved_at` when transitioning to `resolved`) and appends an immutable row to `complaint_status_history`.

---

## 5. Hybrid AI/ML Architecture (Phase 4 — Implemented, Dev Baseline Mode)

- **Decoupled Module Layout:** All ML preprocessing, model loading, training scripts, evaluation utilities, and hybrid reconciliation live under `backend/app/ml/` (`config.py`, `registry/`, `vision/`, `nlp/`, `severity/`, `hybrid/`, `evaluation/`), isolated from FastAPI routers.
- **Target Classes (7 Seeded Categories):** `Pothole`, `Garbage`, `Broken Streetlight`, `Water Leakage`, `Damaged Road`, `Drainage Problem`, `Other`.
- **Three Independent Components + Reconciliation:**
  - **Vision:** PyTorch MobileNetV3-Small / ResNet18 transfer-learning architecture + Pillow validation/quality checks. **Does not run untrained CNN weights** (`status="unavailable"`, `category=None` when no checkpoint is configured).
  - **NLP:** Scikit-learn TF-IDF + LogisticRegression training pipeline + Unicode/Devanagari-safe preprocessing (`clean_text`). Falls back to an explicitly labelled English + basic Hindi keyword/phrase baseline (`development_baseline`) when no `.joblib` artifact is deployed.
  - **Severity:** Provisional transparent heuristic with explicit uncertainty reporting; never silently downgrades citizen `high`/`critical` reports.
  - **Hybrid Engine:** Weighted fusion (`0.55` vision / `0.45` text) with explicit disagreement detection that always forces `requires_human_review=True`.
- **Human-in-the-Loop Persistence:** Predictions live in `issue_predictions` (preserving history via `is_latest`) and human decisions append to `prediction_review_logs`. Original AI fields are immutable and **never** overwrite `civic_issues.category_id`, `severity`, `status`, or assignments.
- **Non-Blocking & Resilient:** Triggered via FastAPI `BackgroundTasks` after `POST /api/v1/issues/` with its own DB session. Complaint creation never fails if ML is disabled or errors out.
- **Evaluation Honesty:** Zero fake metrics or bundled unverified datasets. See [ML Architecture](ml-architecture.md), [ML Training Guide](ml-training-guide.md), and [ML Model Limitations](ml-model-limitations.md).

---

## 6. Security, Authentication & Privacy Considerations

- **Authentication Strategy (Approved):**
  - **Access Tokens:** Short-lived signed JWT access tokens (`15 min` default) kept **in memory** on the client and sent via `Authorization: Bearer <token>`. Never persisted in `localStorage`.
  - **Refresh Tokens:** Opaque or signed long-lived refresh tokens stored **only** in an `HttpOnly`, `SameSite=Lax` (configurable to `strict`/`none`), `Secure` (enabled in HTTPS environments; `false` only on local HTTP dev) cookie scoped to `/api/v1/auth`.
  - **Token Rotation & Reuse Detection:** Every `/api/v1/auth/refresh` call rotates the refresh token, stores a hashed record in `refresh_tokens` (Phase 3), and revokes the previous token. Reusing a revoked token revokes the entire token family for that session.
- **CSRF Protection:**
  - Double-submit cookie pattern: on login/refresh, the server issues a non-HttpOnly CSRF cookie (`civicsense_csrf`). All state-changing cookie-authenticated requests (`/api/v1/auth/refresh`, `/api/v1/auth/logout`, and any future cookie-auth endpoints) must send the matching value in the `X-CSRF-Token` header; the frontend Axios client attaches it automatically.
  - Strict `Origin` / `CORS_ORIGINS` allowlist with `allow_credentials=True` (never `*`).
- **Password & RBAC Security:** Password hashing via Argon2 (`argon2-cffi`). Role-based access control (`citizen`, `staff`, `admin`) enforced on backend dependencies.
- **Upload Safety:** Enforce strict MIME-type and magic-byte verification, max file size limits, randomized storage filenames (UUIDs), and image re-encoding to strip unsafe metadata/EXIF GPS leakage if required.
- **Database Safety:** Parameterized queries via SQLAlchemy ORM / GeoAlchemy2 only; least-privilege DB role; credentials in `.env` (never committed); TLS required in production.
- **API Hardening:** Explicit CORS allowlist from `CORS_ORIGINS`, rate limiting on auth and upload endpoints, structured error responses without leaking stack traces or SQL errors.
- **Public Map Privacy:** Public complaint views expose issue location and category metadata, never reporter `email`, `phone_number`, or `password_hash`.

---

## 7. Scalability Path (Future — Requires Approval)

| Concern | Initial Architecture | Scale-Up Option (When Needed) |
|---|---|---|
| Spatial queries | **PostGIS `GEOGRAPHY(Point, 4326)` + GIST index** (day one) | Partitioning by region/time + clustering rollups |
| Image storage | Local filesystem directory (dev) | S3 / GCS / MinIO with presigned uploads |
| ML inference | Decoupled `app/ml/` module (lazy-loaded singleton on CPU) | Dedicated inference microservice or async task queue (Celery/Redis) |
| Analytics queries | Live aggregated SQL / PostGIS queries | Materialized views / nightly rollup tables |
| Reverse proxy & TLS | Direct local dev servers + Dockerized PostGIS | Nginx / Caddy / managed load balancer |

---

## 8. Approved Architectural Decisions

| Area | Approved Decision |
|---|---|
| Architecture style | Modular monolith (no unnecessary microservices); decoupled `app/ml/` module |
| Authentication | Short-lived access JWT (in-memory) + `HttpOnly` refresh cookie with rotation & CSRF protection |
| Primary keys | `UUID` for transactional tables; `SMALLSERIAL` for `complaint_categories` |
| Frontend | React + Vite + **TypeScript (TSX)** + Tailwind CSS |
| Spatial database | **PostgreSQL + PostGIS** from day one via GeoAlchemy2 |
| Local database | **Docker Compose** running a PostGIS-enabled PostgreSQL image with env-driven credentials |
| Migrations | **Alembic** wired to SQLAlchemy `Base.metadata` (excluding PostGIS system tables) |
