# Owner: Shared | Module: Auth
from uuid import UUID

from sqlalchemy.orm import Session

from app.auth.repository import AuthRepository
from app.auth.schemas import (
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.core.dependencies import SELF_REGISTRATION_ROLES
from app.core.security import (
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.shared.exceptions import (
    ConflictException,
    ForbiddenException,
    NotFoundException,
    UnauthorizedException,
)


class AuthService:
    """Business logic for user registration, login, and profile lookup."""

    def __init__(self, db: Session) -> None:
        self.repo = AuthRepository(db)

    def register(self, payload: UserRegisterRequest) -> UserResponse:
        """Register a new user after ensuring email uniqueness and safe role assignment."""
        requested_role = payload.role.strip().lower()
        if requested_role not in SELF_REGISTRATION_ROLES:
            raise ForbiddenException(
                "Self-registration is restricted to standard analyst or procurement_officer roles",
                details={"allowed_roles": sorted(SELF_REGISTRATION_ROLES)},
            )
        existing = self.repo.get_by_email(payload.email)
        if existing:
            raise ConflictException(f"User with email {payload.email} already exists")
        hashed_password = get_password_hash(payload.password)
        user = self.repo.create(
            email=payload.email,
            full_name=payload.full_name,
            hashed_password=hashed_password,
            role=requested_role,
        )
        return UserResponse.model_validate(user)

    def login(self, payload: UserLoginRequest) -> TokenResponse:
        """Verify credentials and issue a signed JWT access token."""
        user = self.repo.get_by_email(payload.email)
        if not user or not verify_password(payload.password, user.hashed_password):
            raise UnauthorizedException("Invalid email or password")
        if not user.is_active:
            raise UnauthorizedException("User account is inactive")
        token = create_access_token(
            subject=str(user.id),
            extra_claims={"role": user.role, "email": user.email},
        )
        return TokenResponse(
            access_token=token,
            user=UserResponse.model_validate(user),
        )

    def get_profile(self, user_id: UUID) -> UserResponse:
        """Retrieve a user profile by UUID."""
        user = self.repo.get_by_id(user_id)
        if not user:
            raise NotFoundException("User not found")
        return UserResponse.model_validate(user)
