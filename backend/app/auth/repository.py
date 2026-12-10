# Owner: Shared | Module: Auth
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.auth.models import User


class AuthRepository:
    """Data-access layer for user accounts."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_email(self, email: str) -> Optional[User]:
        """Find a user by email address."""
        return self.db.query(User).filter(User.email == email).first()

    def get_by_id(self, user_id: UUID) -> Optional[User]:
        """Find a user by UUID."""
        return self.db.query(User).filter(User.id == user_id).first()

    def create(self, email: str, full_name: str, hashed_password: str, role: str) -> User:
        """Persist a new user record."""
        user = User(
            email=email,
            full_name=full_name,
            hashed_password=hashed_password,
            role=role,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
