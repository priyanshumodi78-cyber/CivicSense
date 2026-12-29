# CivicSense — End-to-End Browser Testing Guide

> **Current Status:** Interactive browser automation (Playwright / Chrome DevTools) is **BLOCKED / NOT INSTALLED** in the current local environment (no Playwright browser cache and no active Chrome remote debugging port). Automated API, DB, PostGIS, RBAC, ML, Redis limiter, and frontend build checks **have passed** (`pytest`, `typecheck`, `lint`, `build`).

---

## 1. Prerequisites for Running Manual or Playwright E2E

1. Start PostgreSQL + PostGIS: `docker compose up -d` (using a dedicated test/staging DB — never wipe dev/prod data).
2. Run migrations: `cd backend && alembic upgrade head`.
3. Start backend: `uvicorn app.main:app --reload --port 8000` (with `ML_ENABLED=true` if testing dev-baseline AI banners).
4. Start frontend: `cd frontend && npm run dev` (`http://localhost:5173`).
5. Provision a test official account via the authorized admin provisioning API or script (never add public government registration).

---

## 2. Manual Browser Checklist

### A. Citizen Workflow
- [ ] Open `/citizen`, register a unique test email, log in.
- [ ] Verify `/citizen/dashboard` loads KPI cards, trend chart, status donut, and category chart cleanly (including empty-state behavior).
- [ ] Open `/citizen/report`: pick category, fill title/description, click Leaflet map (or test browser geolocation), upload valid PNG/JPEG/WebP, verify preview, submit.
- [ ] Verify complaint appears in `/citizen/complaints` and retry preserves `Idempotency-Key`.
- [ ] Open `/citizen/complaints/:id`: verify authenticated image loads via `SafeImage`, public status history shows no internal remarks, and AI banner displays *"AI-generated suggestion – pending human verification"*.
- [ ] Check `/citizen/notifications` read/unread toggle and log out cleanly.

### B. Government Workflow
- [ ] Open `/government/login`, sign in with provisioned official account.
- [ ] Verify `/government/dashboard` KPIs, filters (date/period/category/severity/status), Plotly charts (line, donut, bars, heatmap), PostGIS Density / DBSCAN Hotspot map toggle, and department table.
- [ ] Open `/government/complaints`, open a scoped complaint, inspect Vision/NLP breakdown, record an `accepted` / `corrected` / `rejected` review, perform a permitted status transition with confirmation modal.
- [ ] Submit a personal report via `/government/report`, confirm it appears in `/government/my-reports` and NOT in unauthorized government management views.
- [ ] Log out cleanly.

### C. Security & Isolation Checks
- [ ] Unauthenticated visit to `/citizen/dashboard` and `/government/dashboard` redirects to respective login pages.
- [ ] Citizen attempting `/government/login` or `/api/v1/government/*` is rejected.
- [ ] Direct browser navigation to `/api/v1/uploads/images/<filename>` without auth header returns `401`.
- [ ] DevTools check: `localStorage` and `sessionStorage` contain **zero** access/refresh tokens; browser console shows zero uncaught errors.
