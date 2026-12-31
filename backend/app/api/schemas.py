"""Request/response schemas for the HTTP layer.

These are deliberately separate from the `app.models.*` documents:
documents carry database concerns (`_id`, `created_by`, hashes), while API
schemas describe exactly what a client may send or receive - a password
hash can never leak into a response because it simply does not exist here.
"""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.audit import AuditStatus, ResourceType
from app.models.patient import Sex, validate_date_of_birth
from app.models.screening import ScreeningStatus, ScreeningType
from app.models.user import UserRole
from app.utils.validators import clean_name

# --------------------------------------------------------------------------- #
# auth
# --------------------------------------------------------------------------- #
class LoginRequest(BaseModel):
    """JSON body for POST /auth/login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    """Safe user representation - never includes `password_hash`."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=120)
    role: UserRole = UserRole.HEALTH_WORKER
    is_active: bool = True

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str) -> str:
        return clean_name(value)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, value: str) -> str:
        return value.strip().lower()


class SignupRequest(BaseModel):
    """Public self-registration body (POST /auth/register).

    Deliberately has **no** `role`/`is_active` field: a signup always creates
    an active `health_worker`. `extra="forbid"` turns an attempt to smuggle
    `"role": "admin"` into a 422 instead of silently dropping it, and
    administrators create privileged accounts through POST /users instead.
    """

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=120)

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str) -> str:
        return clean_name(value)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, value: str) -> str:
        return value.strip().lower()


class UserUpdate(BaseModel):
    """Partial update; all fields optional (at least one must be present)."""

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=72)
    role: UserRole | None = None
    is_active: bool | None = None

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str | None) -> str | None:
        return clean_name(value) if value is not None else value


# --------------------------------------------------------------------------- #
# patients
# --------------------------------------------------------------------------- #
class PatientCreate(BaseModel):
    """Create a patient record. `patient_id` is optional (auto-generated)."""

    patient_id: str | None = Field(
        default=None,
        min_length=3,
        max_length=32,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$",
    )
    full_name: str = Field(min_length=2, max_length=120)
    date_of_birth: date
    sex: Sex = Sex.UNKNOWN
    phone: str | None = Field(default=None, max_length=20, pattern=r"^\+?[0-9 ()\-]{6,20}$")
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str) -> str:
        return clean_name(value)

    @field_validator("date_of_birth")
    @classmethod
    def _check_dob(cls, value: date) -> date:
        return validate_date_of_birth(value)


class PatientUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    date_of_birth: date | None = None
    sex: Sex | None = None
    phone: str | None = Field(default=None, max_length=20, pattern=r"^\+?[0-9 ()\-]{6,20}$")
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str | None) -> str | None:
        return clean_name(value) if value is not None else value

    @field_validator("date_of_birth")
    @classmethod
    def _check_dob(cls, value: date | None) -> date | None:
        return validate_date_of_birth(value) if value is not None else value


class PatientOut(BaseModel):
    """Patient as seen by a client (ObjectId rendered as a hex string)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    patient_id: str
    full_name: str
    date_of_birth: date
    sex: Sex
    phone: str | None = None
    notes: str | None = None
    is_active: bool
    created_by: str
    created_at: datetime
    updated_at: datetime


# --------------------------------------------------------------------------- #
# screening history (lightweight - full results arrive in phase 5)
# --------------------------------------------------------------------------- #
class ScreeningSummary(BaseModel):
    """One row of a patient's screening history."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    type: ScreeningType
    status: ScreeningStatus
    report_file_id: str | None = None
    created_by: str
    created_at: datetime
    updated_at: datetime


# --------------------------------------------------------------------------- #
# audit trail
# --------------------------------------------------------------------------- #
class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor_id: str | None = None
    actor_email: str
    action: str
    resource_type: ResourceType
    resource_id: str | None = None
    status: AuditStatus
    detail: dict | None = None
    ip: str | None = None
    user_agent: str | None = None
    ts: datetime
