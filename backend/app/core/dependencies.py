# Owner: Shared | Module: Core
from typing import Callable
from uuid import UUID

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.security import decode_access_token
from app.database.session import get_db
from app.shared.exceptions import ForbiddenException, UnauthorizedException

ROLE_ANALYST = "analyst"
ROLE_PROCUREMENT_OFFICER = "procurement_officer"
ROLE_REVIEWER = "reviewer"
ROLE_SUPERVISOR = "supervisor"
ROLE_VIGILANCE_OFFICER = "vigilance_officer"
ROLE_ADMIN = "admin"

SELF_REGISTRATION_ROLES = frozenset({ROLE_ANALYST, ROLE_PROCUREMENT_OFFICER})
ALL_ROLES = frozenset({
    ROLE_ANALYST,
    ROLE_PROCUREMENT_OFFICER,
    ROLE_REVIEWER,
    ROLE_SUPERVISOR,
    ROLE_VIGILANCE_OFFICER,
    ROLE_ADMIN,
})

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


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


def get_current_user(
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> User:
    """Load the authenticated, active User record from the database."""
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedException("Authenticated user not found or inactive")
    return user


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    """Return a FastAPI dependency enforcing that the authenticated user holds an allowed role."""

    def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role == ROLE_ADMIN or current_user.role in allowed_roles:
            return current_user
        raise ForbiddenException(
            "Insufficient permissions for this action",
            details={"required_roles": list(allowed_roles), "current_role": current_user.role},
        )

    return _role_guard
