# CivicSense — Database Backup & Recovery Strategy

> **Safety Notice:** Never run destructive restore commands (`DROP DATABASE`, `pg_restore --clean`) against an active production or development database without verified backups and explicit approval.

---

## 1. Logical Backup (`pg_dump`)

Execute from a host with network access to PostgreSQL (credentials supplied via environment / `.pgpass`, never hardcoded in scripts):

```bash
export PGPASSWORD="<supply-via-secret-store>"
BACKUP_FILE="civicsense_$(date -u +%Y%m%dT%H%M%SZ).dump"

pg_dump \
  --host="<db-host>" \
  --port=5432 \
  --username="<db-user>" \
  --format=custom \
  --no-owner \
  --no-acl \
  --file="$BACKUP_FILE" \
  civicsense_db
```

For Docker Compose (`docker-compose.prod.yml`):
```bash
docker compose -f docker-compose.prod.yml exec -T db \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner --no-acl \
  > "civicsense_$(date -u +%Y%m%dT%H%M%SZ).dump"
```

---

## 2. Backup Verification (Restore Drill)

Always test restores on a **separate empty scratch database** — never overwrite production:

```bash
createdb -U "<db-user>" civicsense_restore_verify
psql -U "<db-user>" -d civicsense_restore_verify -c "CREATE EXTENSION IF NOT EXISTS pgcrypto; CREATE EXTENSION IF NOT EXISTS postgis;"
pg_restore -U "<db-user>" -d civicsense_restore_verify --no-owner --no-acl "$BACKUP_FILE"
psql -U "<db-user>" -d civicsense_restore_verify -c "SELECT count(*) FROM issue_categories; SELECT count(*) FROM civic_issues;"
```

Confirm Alembic revision matches:
```bash
psql -U "<db-user>" -d civicsense_restore_verify -c "SELECT version_num FROM alembic_version;"
```

---

## 3. Recommended Retention Policy

- **Daily backups:** keep 7–14 days.
- **Weekly backups:** keep 4–8 weeks.
- **Monthly backups:** keep 6–12 months (encrypted at rest in off-host object storage).
- **Pre-migration backups:** always take a manual snapshot immediately before running `alembic upgrade head`.

---

## 4. Media Uploads & Recovery Considerations

PostgreSQL stores **metadata only** (`uploaded_images`, `civic_issues.image_url`). Actual image binaries live in `UPLOAD_DIR` (volume `civicsense_prod_uploads` or future object storage). Back up both PostgreSQL and image storage together on aligned schedules.
