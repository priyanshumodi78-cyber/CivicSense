"""Alembic migration environment configured for SQLAlchemy 2.0 + PostGIS."""

from logging.config import fileConfig

from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy import engine_from_config, pool, text

from app.core.config import get_settings
from app.database.session import Base

# Import ORM model package so Base.metadata discovers all tables and indexes.
from app import models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# PostGIS-managed metadata tables that Alembic must ignore during autogenerate.
IGNORED_TABLES = {
    "spatial_ref_sys",
    "geography_columns",
    "geometry_columns",
    "raster_columns",
    "raster_overviews",
}
IGNORED_SCHEMAS = {"tiger", "tiger_data", "topology"}


def include_object(object_, name, type_, reflected, compare_to):
    """Filter out PostGIS system tables and schemas during autogenerate."""
    if type_ == "table":
        if name in IGNORED_TABLES or getattr(object_, "schema", None) in IGNORED_SCHEMAS:
            return False
    return alembic_helpers.include_object(object_, name, type_, reflected, compare_to)


def get_database_url() -> str:
    """Resolve DATABASE_URL strictly from environment settings."""
    url = get_settings().DATABASE_URL
    if not url or not url.strip():
        raise RuntimeError(
            "DATABASE_URL is not configured. Copy backend/.env.example to "
            "backend/.env and set your PostgreSQL + PostGIS connection string."
        )
    return url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (SQL script generation)."""
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        process_revision_directives=alembic_helpers.writer,
        render_item=alembic_helpers.render_item,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode against PostgreSQL + PostGIS."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = get_database_url()

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        # Restrict reflection to public schema so PostGIS tiger/topology tables
        # exposed via search_path in postgis/postgis Docker images are ignored.
        # Commit immediately so SQLAlchemy 2.x autobegin does not wrap and roll back
        # Alembic's migration transaction on exit.
        connection.execute(text("SET search_path TO public"))
        connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            process_revision_directives=alembic_helpers.writer,
            render_item=alembic_helpers.render_item,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
