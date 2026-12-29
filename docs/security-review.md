# CivicSense — Security Review Summary (Phase 6)

> **Scope Disclaimer:** This is an internal engineering & code-level security audit verified with automated tests (`pytest`, `npm run lint`, `npm run typecheck`, hygiene checks). **No external third-party penetration test has been performed.**

---

## 1. Controls Implemented & Verified

| Area | Control | Status |
|---|---|---|
| **Passwords** | Argon2id hashing (`argon2-cffi`); hashes never returned | Verified |
| **Access JWTs** | Short-lived (`15m`), kept strictly in React memory (never `localStorage`/`sessionStorage`) | Verified |
| **Refresh Tokens** | `HttpOnly` cookie scoped to `/api/v1/auth`, SHA-256 hashed in DB, rotation + reuse revocation | Verified |
| **CSRF** | Double-submit cookie (`civicsense_csrf`) vs `X-CSRF-Token` using `secrets.compare_digest` | Verified |
| **CORS** | Explicit allowlist; `*` rejected at config load; production requires `https://` | Verified |
| **RBAC & Portal Isolation** | Centralized deps enforce citizen vs government roles, active verified memberships, and authority/department scoping | Verified |
| **Official Personal Complaints** | Officials may file/track personal reports without gaining status/internal-note privileges | Verified |
| **Image Uploads & Privacy** | Magic-byte checks, size cap, server UUID filenames, authenticated ownership/duty-scoped retrieval, `nosniff`, `Cache-Control: private` | Verified |
| **Orphan Image Cleanup** | Dry-run default, DB reference check, strict basename + `resolve()` anchor | Verified |
| **Rate Limiting** | In-memory (dev/test) + atomic Redis Lua script (multi-worker prod); security-sensitive scopes fail closed (`503`) on Redis outage | Verified |
| **Trusted Proxy IP** | `X-Forwarded-For` ignored unless immediate peer IP is in `TRUSTED_PROXY_IPS` | Verified |
| **Idempotency** | DB-backed `Idempotency-Key` with payload hash conflict (`409`) and concurrency safety | Verified |
| **SQL Injection** | Parameterized SQLAlchemy ORM / Core expressions only; allowlisted `date_trunc` units | Verified |
| **Path Traversal** | Strict regex + `resolve()` checks in both `storage_service.py` and `model_registry.py` | Verified |
| **HTTP Hardening** | `X-Request-ID`, `MAX_REQUEST_BODY_BYTES` (`413`), `nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy` | Verified |
| **Secrets & Env Hygiene** | Production validator rejects weak/placeholder secrets & `DEBUG=true`; `.env` files gitignored & CI-checked | Verified |
| **Logging Privacy** | Never logs secrets, tokens, cookies, descriptions, or stack traces in HTTP responses | Verified |

---

## 2. Residual Risks & Manual Checks Required Before Public Launch

1. **External Penetration Test / Dependency Audit:** Run `pip-audit`, `npm audit --omit=dev`, and a formal pen-test before serving real citizen PII.
2. **TLS & Reverse Proxy Configuration:** Terminate HTTPS at your load balancer/reverse proxy, confirm `TRUSTED_PROXY_IPS` matches the proxy IP exactly, and keep `REFRESH_COOKIE_SECURE=true`.
3. **Ephemeral Filesystem vs Object Storage:** Replace `LocalImageStorage` with S3/R2/GCS before deploying to multi-replica or ephemeral PaaS containers.
4. **Redis Persistence / HA:** Use managed HA Redis in production so `auth_login` / `auth_register` remain available (they intentionally fail closed on Redis outage).
5. **Email Verification & Password Reset:** Currently no email/SMS provider is integrated; add verified email/reset flows before large public onboarding.
6. **Interactive Browser E2E:** Run the manual/Playwright checklist in [e2e-testing-guide.md](e2e-testing-guide.md) in a live browser environment before launch.
