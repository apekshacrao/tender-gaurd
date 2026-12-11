# Owner: Shared | Module: Database
from app.database.base import Base
from app.database.session import check_database_connection, engine, is_sqlite


def register_models() -> None:
    """Import all domain models so SQLAlchemy metadata discovers every table."""
    import app.auth.models  # noqa: F401
    import app.modules.tender.models  # noqa: F401
    import app.modules.bidder.models  # noqa: F401
    import app.modules.investigation.models  # noqa: F401
    import app.modules.contracts.models  # noqa: F401
    import app.shared.audit  # noqa: F401


def init_db() -> None:
    """Register models and initialize schema (via Alembic on PostgreSQL, create_all on SQLite)."""
    register_models()
    if is_sqlite:
        Base.metadata.create_all(bind=engine)
        return
    # On PostgreSQL, schema DDL is managed by Alembic migrations (`alembic upgrade head`).
    check_database_connection()
