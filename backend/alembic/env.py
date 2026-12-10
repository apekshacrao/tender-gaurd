# Owner: Vishal | Module: Database Migrations
from logging.config import fileConfig
from pathlib import Path
import sys

from alembic import context
from sqlalchemy import JSON, create_engine, pool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.database.base import Base
from app.database.init_db import register_models

# Ensure all domain ORM models are imported so Base.metadata discovers every table.
register_models()

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    """Return the configured database URL from application settings."""
    return settings.DATABASE_URL


def compare_server_default(
    migration_context,
    inspected_column,
    metadata_column,
    inspected_default,
    metadata_default,
    rendered_metadata_default,
) -> bool | None:
    """Handle PostgreSQL JSON server_default comparison without triggering `json = unknown`."""
    if isinstance(metadata_column.type, JSON):
        if inspected_default is None and rendered_metadata_default is None:
            return False
        norm_inspected = (inspected_default or "").replace("::jsonb", "").replace("::json", "").strip()
        norm_rendered = (rendered_metadata_default or "").replace("::jsonb", "").replace("::json", "").strip()
        return norm_inspected != norm_rendered
    return None


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without opening a live DBAPI connection."""
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=compare_server_default,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using a NullPool SQLAlchemy engine."""
    connectable = create_engine(
        get_database_url(),
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=compare_server_default,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
