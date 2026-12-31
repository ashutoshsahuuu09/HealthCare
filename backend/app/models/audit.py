"""Append-only audit trail documents."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import Field

from app.models.common import MongoBase, OID, utcnow


class ResourceType(str, Enum):
    AUTH = "auth"
    USER = "user"
    PATIENT = "patient"
    SCREENING = "screening"
    REPORT = "report"
    FILE = "file"
    DASHBOARD = "dashboard"


class AuditStatus(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"


class AuditDoc(MongoBase):
    """Document for the `audit_logs` collection.

    `action` is namespaced: `<resource>.<verb>` e.g. `patient.create`,
    `screening.view`, `auth.login`, `report.download`.
    """

    actor_id: OID | None = None
    actor_email: str = Field(min_length=3, max_length=254)
    action: str = Field(
        min_length=3, max_length=64, pattern=r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$"
    )
    resource_type: ResourceType
    resource_id: str | None = Field(default=None, max_length=64)
    status: AuditStatus = AuditStatus.SUCCESS
    detail: dict[str, Any] | None = None
    ip: str | None = Field(default=None, max_length=64)
    user_agent: str | None = Field(default=None, max_length=256)
    ts: datetime = Field(default_factory=utcnow)
