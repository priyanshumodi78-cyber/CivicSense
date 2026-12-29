# CivicSense — Database Schema (PostgreSQL 16 + PostGIS 3.4)

> **Status:** Phase 4 Hybrid AI/ML schema implemented (`alembic` revision **`0004_ai_predictions`**).
> **Target Engine:** PostgreSQL 16 + **PostGIS 3.4** (`postgis/postgis:16-3.4`).

## 1. Required Extensions

| Extension | Purpose |
|---|---|
| `pgcrypto` | Portable `gen_random_uuid()` default UUID generation |
| `postgis` | `GEOGRAPHY(POINT, 4326)`, `GEOMETRY(MULTIPOLYGON, 4326)`, `ST_Covers`, `ST_DWithin`, `ST_Distance`, `ST_IsValid`, and GiST spatial indexing |

Both extensions are enabled idempotently in migration `0001_initial_phase2`.

---

## 2. PostgreSQL Enum Types

- `user_role`: `'citizen'`, `'admin'` *(Phase 2 compat)*, `'government_official'`, `'department_admin'`, `'authority_admin'`, `'super_admin'`
- `issue_severity`: `'low'`, `'medium'`, `'high'`, `'critical'`
- `issue_status`: `'reported'`, `'verified'`, `'in_progress'`, `'resolved'`, `'rejected'`
- `authority_type`: `'state_government'`, `'district_administration'`, `'municipal_corporation'`, `'municipality'`, `'nagar_panchayat'`, `'gram_panchayat'`, `'block_administration'`, `'other'`
- `assignment_status`: `'unassigned'`, `'needs_manual_review'`, `'jurisdiction_identified'`, `'authority_assigned'`, `'department_assigned'`, `'official_assigned'`, `'reassigned'`, `'in_progress'`, `'resolved'`, `'rejected'`
- `notification_type`: `'issue_assigned_authority'`, `'issue_assigned_department'`, `'issue_assigned_official'`, `'issue_reassigned'`, `'issue_status_changed'`, `'issue_resolved'`, `'issue_rejected'`

---

## 3. Tables Summary

### Core Citizen & Issue Tables (`0001_initial_phase2`, extended in `0002_dual_portal_routing`)
- **`users`**: UUID PK, `full_name`, lowercase unique `email`, Argon2id `hashed_password`, `phone_number`, `role` (`user_role`), `is_active`, `is_verified`, plus official fields `employee_id` (unique, never exposed in public responses), `official_verified`, `official_verified_at`.
- **`issue_categories`**: `SMALLSERIAL` PK, unique `name`, `description`, `is_active`. Idempotently seeded with: `Pothole`, `Garbage`, `Broken Streetlight`, `Water Leakage`, `Damaged Road`, `Drainage Problem`, `Other`.
- **`civic_issues`**: UUID PK, `citizen_id` FK, `category_id` FK, `title`, `description`, `image_url`, `location` (`GEOGRAPHY(POINT, 4326)`, GiST index `idx_civic_issues_location_gist`), `address`, `severity`, `status` (`issue_status`), `ai_confidence` (`0..1`), `resolved_at`, plus routing fields `jurisdiction_id` FK, `authority_id` FK, `department_id` FK, `assigned_official_id` FK, `assignment_status` (`assignment_status`).
- **`issue_status_history`**: UUID PK, `issue_id` FK, `old_status`, `new_status`, `changed_by` FK, `remarks`, `is_internal` (hidden from citizens), `created_at`.
- **`refresh_tokens`**: UUID PK, `user_id` FK, unique SHA-256 `token_hash` (no raw tokens stored), `expires_at`, `revoked_at`, `created_at`.

### Dual Portal, Routing & Notification Tables (`0002_dual_portal_routing`)
- **`government_authorities`**: UUID PK, `name`, `authority_type`, self-referencing `parent_authority_id` FK, unique nullable `official_code`, `state`, `district`, `address`, `contact_email`, `is_active`, timestamps.
- **`jurisdictions`**: UUID PK, `authority_id` FK, `name`, `boundary` (`GEOMETRY(MULTIPOLYGON, 4326)`, GiST index `idx_jurisdictions_boundary_gist`), `routing_priority`, `is_active`, timestamps.
- **`government_departments`**: UUID PK, `authority_id` FK, `name`, `department_code` (unique per authority), `description`, `is_active`, timestamps.
- **`government_official_assignments`**: UUID PK, `user_id` FK, `authority_id` FK, nullable `department_id` FK (null = authority-wide access), `designation`, `is_verified`, `is_active`, timestamps.
- **`category_department_mappings`**: UUID PK, `authority_id` FK, `category_id` FK (unique per authority+category), `department_id` FK, `is_active`, timestamps.
- **`issue_assignments`**: UUID PK, `issue_id` FK, `authority_id` FK, `department_id` FK, `assigned_to_user_id` FK, `assigned_by_user_id` FK, `assignment_status`, `is_current`, `is_internal`, `remarks`, `assigned_at`, `completed_at`.
- **`notifications`**: UUID PK, `recipient_user_id` FK, nullable `issue_id` FK, `notification_type`, `title`, `message`, `is_read`, `created_at`, `read_at`.

### Security Hardening Tables (`0003_security_hardening`)
- **`uploaded_images`**: UUID PK, unique `filename` (`VARCHAR(64)` UUID filename), `uploader_id` FK (`users.id`), `content_type`, `size_bytes`, `created_at` — tracks image ownership for authenticated retrieval (no binary blobs in DB).
- **`idempotency_keys`**: UUID PK, `user_id` FK (`users.id`), `key` (`VARCHAR(128)`), `request_hash` (canonical SHA-256), nullable `issue_id` FK (`civic_issues.id`), `status_code`, `response_json` (`JSONB`), `created_at`, `expires_at`, `UNIQUE (user_id, key)` — prevents duplicate/concurrent complaint submissions.

### Hybrid AI/ML Prediction Tables (`0004_ai_predictions`)
- **`issue_predictions`**: UUID PK, `issue_id` FK (`civic_issues.id`, indexed), nullable `predicted_category_id` FK (`issue_categories.id`), nullable `predicted_severity` (`issue_severity`), `severity_uncertainty`, `image_prediction` (`JSONB`), `text_prediction` (`JSONB`), nullable `overall_confidence` (`NUMERIC(5,4)`), `model_version`, `prediction_mode` (`trained` | `development_baseline` | `unavailable`), `prediction_status` (`completed` | `partial` | `failed` | `unavailable`), `explanation`, `error_message`, `requires_human_review`, `is_latest` (preserves historical prediction runs), `review_status` (`pending` | `accepted` | `corrected` | `rejected`), nullable `reviewed_category_id` FK, nullable `reviewed_severity`, nullable `reviewed_by` FK (`users.id`), `review_notes`, `reviewed_at`, `created_at`, `updated_at`.
  - Original AI columns are immutable once persisted and never overwrite `civic_issues.category_id`, `severity`, `status`, or assignments.
- **`prediction_review_logs`**: UUID PK, `prediction_id` FK (`issue_predictions.id`), `issue_id` FK (`civic_issues.id`), `decision` (`accepted` | `corrected` | `rejected`), nullable `reviewed_category_id` FK, nullable `reviewed_severity`, `notes`, `reviewed_by` FK (`users.id`), `created_at` — append-only human verification audit trail.

---

## 4. Spatial Routing Rules (`ST_Covers`)

1. Active jurisdictions (`is_active = TRUE`) owned by active authorities are queried using `ST_Covers(boundary, ST_SetSRID(ST_MakePoint(lon, lat), 4326))` (boundary-inclusive).
2. If **0** jurisdictions match: issue remains `unassigned` (never silently routed elsewhere).
3. If **multiple** jurisdictions overlap: resolved deterministically by:
   1. Higher `routing_priority`
   2. Deeper authority hierarchy (child local body beats parent district/state)
   3. Smaller polygon area (`ST_Area(boundary::geography)`)
4. If multiple distinct authorities remain tied across all criteria: flagged `needs_manual_review`.
5. If a single authority wins: `category_department_mappings` is queried for `(authority_id, category_id)`. If mapped, `department_assigned`; otherwise `authority_assigned`.

---

## 5. Migration Commands

Run from `backend/` with `backend/.venv` activated:

```bash
alembic current                 # Confirm 0004_ai_predictions (head)
alembic upgrade head            # Apply migrations non-destructively
alembic check                   # Confirm zero drift between ORM & DB
alembic downgrade 0003_security_hardening   # Roll back Phase 4 migration (test DB only!)
```

> **Note on `user_role` enum downgrade:** PostgreSQL does not support dropping individual labels from an existing enum type, so downgrading `0002_dual_portal_routing` removes all new tables/columns/enums while leaving the extra `user_role` enum labels safely unused.
