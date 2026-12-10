# Owner: Shared | Module: Core
from typing import Generator
from uuid import UUID

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.session import SessionLocal
from app.shared.exceptions import UnauthorizedException

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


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


def get_current_user_id(token: str | None = Depends(oauth2_scheme)) -> UUID:
    """Extract and validate the authenticated user's UUID from the Bearer token."""
    if not token:
        raise UnauthorizedException("Authentication credentials were not provided")
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise UnauthorizedException("Invalid or expired authentication token")
    try:
        return UUID(str(payload["sub"]))
    except ValueError as exc:
        raise UnauthorizedException("Malformed token subject") from exc
