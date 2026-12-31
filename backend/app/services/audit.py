"""Audit logging service.

Every mutating action in the API calls :func:`write_audit` so the
`audit_logs` collection answers: who did what, to which record, when, from
where, and did it succeed.
"""
from __future__ import annotations

import logging
from enum import Enum
from typing import Any

from bson import ObjectId

from app.models.audit import AuditDoc, AuditStatus, ResourceType
from app.utils.pagination import PageParams

logger = logging.getLogger(__name__)


def _enum_value(value: Enum | str) -> str:
    """Plain value of an enum (str() on a (str, Enum) yields 'Class.MEMBER')."""
    return value.value if isinstance(value, Enum) else str(value)


async def write_audit(
    database,
    *,
    actor_id: ObjectId | str | None,
    actor_email: str,
    action: str,
    resource_type: ResourceType | str,
    resource_id: str | ObjectId | None = None,
    status: AuditStatus | str = AuditStatus.SUCCESS,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
) -> ObjectId:
    """Append one audit entry. Never raises into the request path."""
    doc = AuditDoc(
        actor_id=actor_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        status=status,
        detail=detail,
        ip=ip,
        user_agent=user_agent,
    )
    try:
        result = await database.audit_logs.insert_one(doc.to_mongo())
    except Exception:  # pragma: no cover - auditing must not break requests
        logger.exception("failed to write audit entry for %s", action)
        return ObjectId()
    return result.inserted_id


async def audit_from_request(
    request,
    database,
    *,
    actor_id: ObjectId | str | None,
    actor_email: str | None,
    action: str,
    resource_type: ResourceType | str,
    resource_id: str | ObjectId | None = None,
    status: AuditStatus | str = AuditStatus.SUCCESS,
    detail: dict[str, Any] | None = None,
) -> ObjectId | None:
    """Audit helper for route handlers: pulls IP + user agent off the request.

    Never raises - a broken audit write must not fail the business request
    (the entry itself is already best-effort inside :func:`write_audit`).
    """
    ip: str | None = None
    user_agent: str | None = None
    if request is not None:
        if getattr(request, "client", None) is not None:
            ip = str(request.client.host or "")[:64] or None
        header = request.headers.get("user-agent")
        if header:
            user_agent = header[:256]
    return await write_audit(
        database,
        actor_id=actor_id,
        actor_email=(actor_email or "anonymous")[:254],
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        detail=detail,
        ip=ip,
        user_agent=user_agent,
    )


async def list_audit_logs(
    database,
    *,
    actor_id: ObjectId | str | None = None,
    resource_type: ResourceType | str | None = None,
    action: str | None = None,
    status: AuditStatus | str | None = None,
    params: PageParams | None = None,
) -> tuple[list[AuditDoc], int]:
    """Filtered, newest-first page of audit entries + total match count."""
    params = params or PageParams()
    query: dict[str, Any] = {}
    if actor_id is not None:
        query["actor_id"] = actor_id if isinstance(actor_id, ObjectId) else ObjectId(actor_id)
    if resource_type is not None:
        query["resource_type"] = _enum_value(resource_type)
    if action is not None:
        query["action"] = action
    if status is not None:
        query["status"] = _enum_value(status)

    total = await database.audit_logs.count_documents(query)
    cursor = (
        database.audit_logs.find(query)
        .sort("ts", -1)
        .skip(params.skip)
        .limit(params.size)
    )
    raw = await cursor.to_list(length=params.size)
    return [AuditDoc.model_validate(doc) for doc in raw], total
