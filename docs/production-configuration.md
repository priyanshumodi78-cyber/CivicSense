# CivicSense — Production Configuration Guide

> **Rule:** Never commit `.env` or `.env.production` files. Generate all secrets outside source control (`openssl rand -hex 32`).

---

## 1. Environment Profiles

`ENVIRONMENT` accepts: `development` | `testing` | `staging` | `production`.

When `ENVIRONMENT=production`, `Settings.validate_production_settings()` **fails fast at startup** (without echoing secret values) if:
- `DEBUG` is `true`
- `DATABASE_URL` is missing or still contains `CHANGE_ME`
- `JWT_SECRET_KEY` is missing, shorter than 32 characters, or contains `CHANGE_ME`
- `REFRESH_COOKIE_SECURE` is `false`
- `CORS_ORIGINS` is empty, contains `*`, or contains any non-`https://` origin
- `RATE_LIMIT_BACKEND=redis` without `REDIS_URL`

---

## 2. Backend Environment Variables (`backend/.env` or Container Env)

| Variable | Dev Default | Production Requirement | Purpose |
|---|---|---|---|
| `ENVIRONMENT` | `development` | `production` | Activates strict startup validation |
| `DEBUG` | `false` | `false` | Disables FastAPI debug traces |
| `LOG_LEVEL` | `INFO` | `INFO` or `WARNING` | Structured log verbosity |
| `LOG_JSON` | `false` | `true` | JSON logs for log aggregators |
| `MAX_REQUEST_BODY_BYTES` | `12582912` (12 MB) | `12582912` | Early `413` protection before upload parsing |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | Explicit `https://` allowlist | Never `*` with credentials |
| `DATABASE_URL` | Local PostGIS URL | Managed PostGIS URL | SQLAlchemy/Psycopg 3 connection string |
| `DB_POOL_SIZE` | `5` | Tune to DB max_conns | Base SQLAlchemy QueuePool size |
| `DB_MAX_OVERFLOW` | `10` | Tune to DB max_conns | Burst connections above pool size |
| `DB_POOL_TIMEOUT_SECONDS` | `30` | `30` | Pool checkout timeout |
| `DB_POOL_RECYCLE_SECONDS` | `1800` | `1800` | Recycle stale TCP connections |
| `JWT_SECRET_KEY` | Random dev secret | ≥32-char random secret | HS256 signing key (never fallback) |
| `REFRESH_COOKIE_SECURE` | `false` | `true` | HTTPS-only refresh cookie |
| `REFRESH_COOKIE_SAMESITE` | `lax` | `lax` or `strict` | CSRF defense (`none` requires `Secure=true`) |
| `RATE_LIMIT_ENABLED` | `true` | `true` | Master toggle |
| `RATE_LIMIT_BACKEND` | `memory` | `redis` (multi-worker) | Shared atomic Lua limiter |
| `REDIS_URL` | empty | `rediss://...` or `redis://redis:6379/0` | Required when backend is `redis` |
| `RATE_LIMIT_FAIL_CLOSED_SCOPES` | `["auth_register","auth_login","auth_refresh","issue_create","upload_image"]` | Keep defaults | Return `503` if Redis is down |
| `TRUSTED_PROXY_IPS` | `[]` | Exact LB/proxy IPs | Only trust `X-Forwarded-For` from listed peers |
| `UPLOAD_DIR` | `./uploads` | Persistent volume or object store | UUID-named image directory |
| `ML_ENABLED` | `true` | `false` or `true` | App boots cleanly either way |
| `ML_AUTO_PREDICT_ON_CREATE` | `true` | Tune for CPU/RAM | Non-blocking `BackgroundTasks` prediction |
| `ML_DEV_BASELINE_ENABLED` | `true` | Explicit team choice | Labelled baseline only (never fake trained ML) |
| `ANALYTICS_MAX_DATE_RANGE_DAYS` | `366` | `366` | Prevents unbounded time-series scans |

---

## 3. Frontend Environment Variables (Build-Time `VITE_*`)

`VITE_*` variables are compiled into static browser bundles — **never** place secrets here.

| Variable | Dev Default | Production Example |
|---|---|---|
| `VITE_API_BASE_URL` | `http://localhost:8000/api/v1` | `https://api.your-domain.example/api/v1` (or `/api/v1` behind Nginx proxy) |
| `VITE_CSRF_COOKIE_NAME` | `civicsense_csrf` | Must match backend |
| `VITE_CSRF_HEADER_NAME` | `X-CSRF-Token` | Must match backend |
| `VITE_MAP_TILE_URL` | OpenStreetMap standard | Paid tile provider optional at high volume |
| `VITE_ENABLE_ML_SUGGESTIONS` | `false` | Optional UI toggle |
