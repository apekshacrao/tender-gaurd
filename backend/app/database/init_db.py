# Owner: Shared | Module: Database
from app.database.base import Base
from app.database.session import engine


def register_models() -> None:
    """Import all domain models so SQLAlchemy metadata discovers every table."""
    import app.auth.models  # noqa: F401
    import app.modules.tender.models  # noqa: F401
    import app.modules.bidder.models  # noqa: F401
    import app.modules.investigation.models  # noqa: F401
    import app.modules.contracts.models  # noqa: F401


def init_db() -> None:
    """Create database tables for all registered ORM models."""
    register_models()
    Base.metadata.create_all(bind=engine)
