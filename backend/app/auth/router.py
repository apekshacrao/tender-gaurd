# Owner: Shared | Module: Auth
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.schemas import (
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.auth.service import AuthService
from app.core.dependencies import get_current_user_id, get_db
from app.shared.schemas import APIResponse

router = APIRouter()


@router.post(
    "/register",
    response_model=APIResponse[UserResponse],
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    payload: UserRegisterRequest,
    db: Session = Depends(get_db),
) -> APIResponse[UserResponse]:
    """Register a new user account."""
    user = AuthService(db).register(payload)
    return APIResponse.ok(data=user, message="User registered successfully")


@router.post("/login", response_model=APIResponse[TokenResponse])
def login_user(
    payload: UserLoginRequest,
    db: Session = Depends(get_db),
) -> APIResponse[TokenResponse]:
    """Authenticate user and return JWT token."""
    token_data = AuthService(db).login(payload)
    return APIResponse.ok(data=token_data, message="Login successful")


@router.get("/me", response_model=APIResponse[UserResponse])
def get_current_user_profile(
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> APIResponse[UserResponse]:
    """Return the authenticated user's profile."""
    profile = AuthService(db).get_profile(user_id)
    return APIResponse.ok(data=profile, message="Profile retrieved")
