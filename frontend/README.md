# CivicSense — Frontend (Phase 3)

Independent **React 19 + Vite + TypeScript (TSX) + Tailwind CSS v4 + Leaflet + Lucide React** dual-portal client connected directly to the FastAPI backend.

## Dual Portals

- **Portal Selector:** `/`
- **Citizen Portal (`/citizen/*`):**
  - `/citizen` — Public landing page
  - `/citizen/register` — Citizen registration (`POST /api/v1/auth/register`)
  - `/citizen/login` — Citizen-scoped login (`portal: "citizen"`)
  - `/citizen/dashboard` — Live counts, recent complaints, recent notifications
  - `/citizen/report` — Report form with backend categories, Leaflet + OpenStreetMap pin picker, browser geolocation, and secure image upload with preview & progress
  - `/citizen/complaints` — Paginated, filterable complaint list
  - `/citizen/complaints/:issueId` — Sanitized detail view (assigned authority, department, public status history, photo, map)
  - `/citizen/notifications` — In-app notification feed with read/unread state & mark-all-read
  - `/citizen/profile` — Authenticated citizen profile
- **Government Official Portal (`/government/*` — NO public registration):**
  - `/government` — Public official portal overview
  - `/government/login` — Government-scoped login (`portal: "government"`)
  - `/government/dashboard` — Live authority-scoped stats, category distribution bars, recent assignments, and Leaflet complaints map
  - `/government/complaints` — Paginated, filterable assigned queue
  - `/government/complaints/:issueId` — Detail view with photo, map, assignment history, status history (including internal notes), and confirmation dialogs for permitted status transitions
  - `/government/departments` — Authorities & departments within caller's scope
  - `/government/notifications` — In-app notifications
  - `/government/profile` — Official profile (verified badge; never exposes `employee_id`)

## Auth & API Client

- Centralized Axios client: `src/api/client.ts` (configured via `VITE_API_BASE_URL`)
- Access JWT held **strictly in memory** (never in `localStorage`)
- `withCredentials: true` sends the `HttpOnly` refresh cookie automatically
- Single-flight silent token refresh with double-submit `X-CSRF-Token` header on `POST`/`PATCH`/mutations

## Local Setup

```bash
cd frontend
cp .env.example .env    # Public VITE_* vars only; never put secrets here
npm install
npm run dev             # http://localhost:5173
```

## Verification Commands

```bash
npm run typecheck       # tsc --noEmit
npm run lint            # eslint .
npm run build           # tsc -b && vite build
```
