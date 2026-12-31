"""User accounts (admin | health_worker)."""
from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import EmailStr, Field, field_validator

from app.models.common import MongoBase, utcnow


class UserRole(str, Enum):
    ADMIN = "admin"
    HEALTH_WORKER = "health_worker"


class UserDoc(MongoBase):
    """Document for the `users` collection."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    # bcrypt hashes are 60 chars; the schema validator enforces >= 10.
    password_hash: str = Field(min_length=10, max_length=200)
    role: UserRole = UserRole.HEALTH_WORKER
    is_active: bool = True
    last_login_at: datetime | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, value: str) -> str:
        return value.strip().lower()
