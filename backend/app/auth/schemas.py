# Owner: Shared | Module: Auth
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserRegisterRequest(BaseModel):
    """Payload to register a new TenderGuard user."""

    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(default="analyst", max_length=50)


class UserLoginRequest(BaseModel):
    """Payload to authenticate an existing user."""

    email: EmailStr
    password: str


class UserResponse(BaseModel):
    """Public user profile returned in API responses."""

    id: UUID
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    """JWT access token response payload."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse
