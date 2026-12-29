# CivicSense — Deployment Architecture & Free-Tier Guide

> **Deployment Status:** **Deployment-ready, NOT deployed.** No external cloud resources or paid services have been provisioned.

---

## 1. Self-Hosted Docker Compose Stack (`docker-compose.prod.yml`)

Separate from local `docker-compose.yml`, the repository provides:
- `backend/Dockerfile` (Python 3.13-slim, non-root `appuser`, 2 Uvicorn workers, `/health/live` check)
- `frontend/Dockerfile` (Node 22 builder → `nginx:1.27-alpine` with security headers, asset caching, SPA fallback, `/api/` reverse proxy)
- `docker-compose.prod.yml` (PostGIS 16-3.4, Redis 7-alpine, backend, frontend)
- `.dockerignore`

### Launch Steps (Run on Your Host / VPS)
1. Create root `.env` with `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`.
2. Create `backend/.env.production` matching [production-configuration.md](production-configuration.md).
3. Run migrations **once** before serving traffic:
   ```bash
   docker compose -f docker-compose.prod.yml run --rm backend alembic upgrade head
   ```
4. Start the stack:
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```
5. Verify probes:
   ```bash
   curl -fsS http://localhost/api/v1/categories >/dev/null && echo "API reachable"
   docker compose -f docker-compose.prod.yml exec backend curl -fsS http://127.0.0.1:8000/health/ready
   ```
6. Put TLS (Let's Encrypt via Caddy / Nginx / Cloudflare) in front of port 80 and set `REFRESH_COOKIE_SECURE=true` and `https://` in `CORS_ORIGINS`.

> **WARNING:** Never run `docker compose down -v` in production — it destroys `civicsense_prod_pgdata` and `civicsense_prod_uploads`.

---

## 2. Free-Tier Cloud Hosting Evaluation

| Layer | Candidate Options | Key PostGIS / Free-Tier Caveats |
|---|---|---|
| **Frontend (Static SPA)** | Cloudflare Pages, Vercel, Netlify | Great free tiers, automatic HTTPS/CDN; set `VITE_API_BASE_URL` at build time. |
| **Backend (FastAPI)** | Render Free Web Service, Fly.io, Railway trial | Free tiers often offer 512 MB RAM and sleep after inactivity (cold starts). PyTorch imports increase RAM footprint — consider keeping `ML_AUTO_PREDICT_ON_CREATE=false` or using CPU-only Torch on low-RAM hosts. |
| **PostgreSQL + PostGIS** | **Supabase** (supports PostGIS extension), **Neon** (supports PostGIS), self-hosted VPS | Verify `CREATE EXTENSION postgis;` is supported before migrating! Many free tiers pause inactive DBs and cap storage (e.g., 500 MB). |
| **Redis (Rate Limiter)** | **Upstash** (free serverless tier), self-hosted container | Check daily command quotas on free tiers; `RATE_LIMIT_BACKEND=memory` works only on single-worker instances. |
| **Image Storage** | Cloudflare R2, Supabase Storage, S3-compatible bucket | Local disk on PaaS containers is **ephemeral** — swap `ImageStorageBackend` to object storage before real public launch. |

*Note: Free-tier limits and pricing change frequently; verify current provider terms before deploying.*

---

## 3. GitHub Actions CI & Secrets

- Workflow: [ci.yml](../.github/workflows/ci.yml) runs on push/PR to `main` and `develop`:
  - Checks no real `.env` files are tracked in Git.
  - Runs backend `compileall`, `pip check`, `alembic upgrade head`, `alembic check`, and `pytest -v` against an ephemeral `postgis/postgis:16-3.4` service container.
  - Runs frontend `npm ci`, `typecheck`, `lint`, and `build`.
- **No automatic production deployment** is configured (prevents accidental credential exposure or unapproved rollouts).
