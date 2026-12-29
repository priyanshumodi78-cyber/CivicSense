# CivicSense — Monitoring, Logging & Operations Guide

## 1. Health & Readiness Endpoints

| Endpoint | Purpose | Success | Failure | Exposed Details |
|---|---|---|---|---|
| `GET /health` | Backward-compatible liveness | `200 OK` | — | Service name, environment |
| `GET /health/live` | Container/orchestrator liveness (zero DB calls) | `200 {"status":"alive"}` | Process crash | None |
| `GET /health/ready` | Checks PostgreSQL (`SELECT 1`), `postgis` extension, and Redis `PING` (if enabled) | `200 {"status":"ready",...}` | `503 {"status":"not_ready",...}` | Booleans/status words only — never URLs, hosts, or passwords |

## 2. Structured Logging & Correlation IDs

- Every HTTP request gets an `X-Request-ID` header (validated if client-supplied, generated UUID otherwise) echoed on responses and attached to every log line (`civicsense.*`).
- Set `LOG_JSON=true` in production for ingestion by Loki, CloudWatch, Datadog, or container log drivers.
- **Privacy guarantees (never logged):** `Authorization` headers, cookies, passwords, JWTs, refresh tokens, CSRF tokens, complaint descriptions, query strings, image contents, or DB credentials.
- **Logged events:** `http_request` (method, path, status, duration_ms), `Unhandled exception` (class name only), `Background ML prediction failed safely`, `Redis rate limiter failure`, and `image_cleanup` counts-only summaries.

## 3. Safe Orphan Image Cleanup Job

Run in **dry-run mode first** (default) from `backend/`:
```bash
# Preview only (zero deletions):
python -m app.services.image_cleanup_service --retention-hours 24

# Execute deletion of unreferenced images older than 24 hours:
python -m app.services.image_cleanup_service --retention-hours 24 --execute
```
- Only deletes `uploaded_images` rows older than `--retention-hours` whose UUID filename is **not** referenced by any `civic_issues.image_url`.
- Strictly anchored inside `UPLOAD_DIR`; missing files are counted safely without failing.
- Never schedule `--execute` until you've verified dry-run output.

## 4. Operational Checks
- Monitor `5xx` counts and `429` (`RATE_LIMIT_EXCEEDED`) spikes.
- Monitor `503` on `/health/ready` or fail-closed auth endpoints (`SERVICE_UNAVAILABLE` indicates Redis outage).
- Periodically review `issue_predictions` failure rates and `prediction_review_logs` disagreement rates once real ML models are trained.
