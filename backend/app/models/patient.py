"""Patient records (demo / synthetic identities only)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum

from pydantic import Field, field_serializer, field_validator

from app.models.common import MongoBase, OID, utcnow


class Sex(str, Enum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"
    UNKNOWN = "unknown"


def validate_date_of_birth(value: date) -> date:
    """Shared DOB rule used by both the DB document and the API schemas.

    Rejects future dates and implausible ages (> 130 years).
    """
    today = utcnow().date()
    if value > today:
        raise ValueError("date_of_birth cannot be in the future")
    if value.year < today.year - 130:
        raise ValueError("date_of_birth is implausibly far in the past")
    return value


class PatientDoc(MongoBase):
    """Document for the `patients` collection.

    `date_of_birth` is stored as a Mongo date (UTC midnight) and serialised to
    `YYYY-MM-DD` in API responses.
    """

    patient_id: str = Field(
        min_length=3,
        max_length=32,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$",
        description="Human readable record code, unique across the clinic",
    )
    full_name: str = Field(min_length=2, max_length=120)
    date_of_birth: datetime
    sex: Sex = Sex.UNKNOWN
    phone: str | None = Field(
        default=None, max_length=20, pattern=r"^\+?[0-9 ()\-]{6,20}$"
    )
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool = True
    created_by: OID
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    @field_validator("date_of_birth", mode="before")
    @classmethod
    def _parse_date_of_birth(cls, value: object) -> datetime:
        if isinstance(value, datetime):
            dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
            return dt
        if isinstance(value, date):
            return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
        if isinstance(value, str):
            text = value.strip()[:10]
            parsed = date.fromisoformat(text)  # raises ValueError on garbage
            return datetime(parsed.year, parsed.month, parsed.day, tzinfo=timezone.utc)
        raise ValueError("date_of_birth must be an ISO date (YYYY-MM-DD)")

    @field_validator("date_of_birth")
    @classmethod
    def _date_of_birth_not_in_future(cls, value: datetime) -> datetime:
        validate_date_of_birth(value.date())  # shared rule (see module docstring)
        return value

    @field_serializer("date_of_birth", when_used="json")
    def _serialise_date_of_birth(self, value: datetime) -> str:
        return value.date().isoformat()
