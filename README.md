# CivicSense — Smart Civic Issue Detection & Resolution Platform

CivicSense is a full-stack data science and civic-tech platform enabling citizens to report, locate, and track municipal issues while giving administrators tools to triage, resolve, and analyze civic complaints using real data and machine learning.

> **Project Status:** **Phase 6 Production Readiness & Final Integration complete (Deployment-Ready — NOT yet deployed)** — Production fail-fast config validation, structured logging + `X-Request-ID`, `GET /health/live` & `GET /health/ready`, PostgreSQL pooling, atomic Redis multi-worker rate limiter (fail-closed for auth/mutations), safe dry-run orphan image cleanup, React `ErrorBoundary`, Dockerfiles + `docker-compose.prod.yml`, GitHub Actions CI (`ci.yml`), and full ops/security documentation. Verified with **65 passing backend tests**, zero Alembic drift (`0004_ai_predictions`), and clean frontend `typecheck`/`lint`/`build`.

---

## Target Civic Issue Categories (Seeded in PostgreSQL)

1. **Pothole**
2. **Garbage**
3. **Broken Streetlight**
4. **Water Leakage**
5. **Damaged Road**
6. **Drainage Problem**
7. **Other**

## Planned Capabilities

- Citizen accounts with role-based access (`citizen`, `staff`, `admin`)
- Image-based civic issue classification (PyTorch / Scikit-learn, human-in-the-loop)
- Interactive map-based reporting & browsing (Leaflet + OpenStreetMap)
- Complaint submission, tracking codes, and immutable status audit history
- Administrative triage, assignment, and resolution workflows
- Data analytics dashboards (Plotly)

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React.js, Vite, TypeScript (TSX), Tailwind CSS v4, Leaflet + OpenStreetMap (Phase 4), Plotly (Phase 6) |
| **Backend** | Python, FastAPI (modular monolith), Uvicorn, Pydantic v2 |
| **Database & ORM** | PostgreSQL 16 + PostGIS 3.4 (Docker Compose), SQLAlchemy 2.0, GeoAlchemy2, Alembic |
| **Auth & Security** | Short-lived access JWT (in memory) + `HttpOnly` refresh cookie rotation + CSRF double-submit header (Phase 3) |
| **Machine Learning** | Python, Scikit-learn, PyTorch (decoupled `backend/app/ml/`, Phase 7) |

## Repository Structure

Frontend and backend are strictly separated with no shared runtime code:

```text
Civicsense/
├── frontend/                  # React + Vite + Tailwind CSS client (scaffold ready)
│   ├── .env.example
│   ├── README.md
│   └── src/
│       ├── api/
│       ├── assets/
│       ├── components/        # common/, layout/, map/, charts/
│       ├── context/
│       ├── hooks/
│       ├── pages/
│       ├── routes/
│       ├── types/
│       └── utils/
├── backend/                   # FastAPI service & ML inference layer
│   ├── .env.example
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py            # Minimal FastAPI entrypoint (GET /health only)
│   │   ├── api/v1/endpoints/  # Versioned REST routers (to be implemented)
│   │   ├── core/              # Env configuration (no hardcoded secrets)
│   │   ├── models/            # SQLAlchemy ORM models (planned)
│   │   ├── schemas/           # Pydantic schemas (planned)
│   │   ├── services/          # Business logic & state machine (planned)
│   │   ├── ml/                # ML inference adapter (planned)
│   │   └── database/          # Engine & session setup
│   └── tests/                 # Pytest suite (planned)
├── docs/
│   ├── architecture.md        # System architecture & open decisions
│   ├── database-schema.md     # PostgreSQL schema & ER diagram
│   ├── api-specification.md   # REST API endpoint contracts
│   └── roadmap.md             # Phased implementation roadmap
├── .gitignore
└── README.md
```

## Documentation

- [System Architecture](docs/architecture.md)
- [PostgreSQL Database Schema](docs/database-schema.md)
- [REST API Specification](docs/api-specification.md)
- [Analytics & Visualization Architecture](docs/analytics-architecture.md)
- [Hybrid AI/ML Architecture](docs/ml-architecture.md)
- [ML Training & Evaluation Guide](docs/ml-training-guide.md)
- [ML Model Limitations](docs/ml-model-limitations.md)
- [Production Configuration](docs/production-configuration.md)
- [Deployment Guide](docs/deployment-guide.md)
- [Backup & Recovery](docs/backup-recovery.md)
- [Monitoring & Logging Guide](docs/monitoring-guide.md)
- [Security Review](docs/security-review.md)
- [E2E Testing Guide](docs/e2e-testing-guide.md)
- [Development Roadmap](docs/roadmap.md)
- [Frontend Setup Guide](frontend/README.md)

## Running Locally (Phase 1 — Independently Runnable Services)

Each service runs independently. Never commit `.env` files containing real credentials.

### 1. Prerequisites

- Node.js 20+ and npm
- Python 3.11+ (Python 3.13 recommended for binary wheel compatibility)
- Docker Desktop / Docker Engine with Compose (for PostgreSQL + PostGIS)

### 2. Database — PostgreSQL + PostGIS (Docker Compose)

```bash
cp .env.example .env             # Set POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB
docker compose up -d
docker compose ps                # Verify `civicsense_postgis` is healthy
```

### 3. Backend — FastAPI + Alembic

```bash
cd backend
python3 -m venv .venv            # Or python3.13 -m venv .venv
source .venv/bin/activate        # macOS/Linux (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
cp .env.example .env             # Match DATABASE_URL to root .env and set JWT_SECRET_KEY
uvicorn app.main:app --reload
```

Verify the backend:
- Health check: `http://localhost:8000/health`
- Interactive OpenAPI docs: `http://localhost:8000/docs`
- Migrations: `alembic current`, `alembic upgrade head`, `alembic check`
- Tests (isolated `civicsense_test_db` — never touches dev DB): `pytest -v`

### 4. Frontend — React + Vite + TypeScript + Tailwind CSS

```bash
cd frontend
cp .env.example .env             # Verify VITE_API_BASE_URL=http://localhost:8000/api/v1
npm install
npm run dev
```

Verify the frontend:
- App URL: `http://localhost:5173`
- Build & typecheck: `npm run build && npm run lint`

## Security & Data Integrity Commitments

- **No hardcoded secrets:** Copy `.env.example` to `.env` locally; `.gitignore` excludes all real `.env` files.
- **No fabricated ML claims:** No synthetic datasets or fake accuracy metrics are included. Model evaluation will be reported only after real dataset curation and reproducible training.
- **Clean separation:** Keep all database access and secrets exclusively inside `backend/`.
