# Owner: Shared | Module: Database
import logging
from typing import Any, Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

is_sqlite = settings.DATABASE_URL.startswith("sqlite")
connect_args: dict[str, Any] = {"check_same_thread": False} if is_sqlite else {}
engine_kwargs: dict[str, Any] = {
    "connect_args": connect_args,
    "pool_pre_ping": True,
}

if not is_sqlite:
    engine_kwargs.update(
        {
            "pool_size": 5,
            "max_overflow": 10,
            "pool_timeout": 10,
            "pool_recycle": 1800,
        }
    )

engine = create_engine(settings.DATABASE_URL, **engine_kwargs)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    except SQLAlchemyError:
        db.rollback()
        raise
    finally:
        db.close()


def get_safe_database_target() -> str:
    """Return a sanitized database URL with credentials removed for safe logging."""
    parsed = make_url(settings.DATABASE_URL)
    return parsed.render_as_string(hide_password=True)


def check_database_connection() -> dict[str, str]:
    """Run a read-only SELECT 1 check and return sanitized connection metadata."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            if is_sqlite:
                return {"backend": "sqlite", "target": get_safe_database_target()}
            row = conn.execute(
                text("SELECT current_database(), current_user, version()")
            ).one()
            return {
                "backend": "postgresql",
                "database": str(row[0]),
                "user": str(row[1]),
                "version": str(row[2]),
                "target": get_safe_database_target(),
            }
    except SQLAlchemyError as exc:
        logger.error(
            "Database connection failed for %s: %s",
            get_safe_database_target(),
            exc.__class__.__name__,
        )
        raise RuntimeError(
            f"Unable to connect to database ({get_safe_database_target()}): "
            f"{exc.__class__.__name__}"
        ) from exc
