-- Automatically enable required PostgreSQL extensions on first container startup.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS postgis;
