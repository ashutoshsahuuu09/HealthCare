"""Audit trail browsing (admin only)."""
from __future__ import annotations

import logging

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.schemas import AuditOut
from app.core.deps import require_admin
from app.db.mongo import get_database
from app.models.audit import AuditStatus, ResourceType
from app.models.user import UserDoc
from app.services.audit import list_audit_logs
from app.utils.pagination import Page, PageParams

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=Page[AuditOut], summary="Browse the audit trail (admin)")
async def get_audit_logs(
    _: UserDoc = Depends(require_admin),
    database=Depends(get_database),
    params: PageParams = Depends(),
    actor_id: str | None = Query(default=None, description="filter by user id"),
    resource_type: ResourceType | None = Query(default=None),
    action: str | None = Query(default=None, max_length=64),
    entry_status: AuditStatus | None = Query(default=None, alias="status"),
) -> Page[AuditOut]:
    """Newest-first, filterable view of who did what, when and with what result."""
    if actor_id is not None and not ObjectId.is_valid(actor_id):
        raise HTTPException(
            # 422: starlette deprecated its HTTP_422_* alias
            status_code=422,
            detail="actor_id must be a 24-character hex id",
        )

    entries, total = await list_audit_logs(
        database,
        actor_id=actor_id,
        resource_type=resource_type,
        action=action,
        status=entry_status,
        params=params,
    )
    items = [AuditOut.model_validate(entry.to_api()) for entry in entries]
    return Page.build(items, total, params)
