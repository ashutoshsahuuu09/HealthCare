"""User account administration (admin only)."""
from __future__ import annotations

import logging
import re

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.schemas import UserCreate, UserOut, UserUpdate
from app.core.deps import require_admin
from app.core.security import hash_password
from app.db.mongo import get_database
from app.models.audit import ResourceType
from app.models.common import utcnow
from app.models.user import UserDoc, UserRole
from app.services.accounts import insert_user
from app.services.audit import audit_from_request
from app.utils.pagination import Page, PageParams

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["users"])

NOT_FOUND = "User not found"
SELF_LOCKOUT = "You cannot change your own role or deactivate your own account"


@router.get("", response_model=Page[UserOut], summary="List accounts (admin)")
async def list_users(
    _: UserDoc = Depends(require_admin),
    database=Depends(get_database),
    params: PageParams = Depends(),
    role: UserRole | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100, description="email/name search"),
) -> Page[UserOut]:
    """Newest-first page of accounts, optionally filtered."""
    query: dict = {}
    if role is not None:
        query["role"] = role.value
    if is_active is not None:
        query["is_active"] = is_active
    if q:
        pattern = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"email": pattern}, {"full_name": pattern}]

    total = await database.users.count_documents(query)
    cursor = (
        database.users.find(query)
        .sort("created_at", -1)
        .skip(params.skip)
        .limit(params.size)
    )
    raw = await cursor.to_list(length=params.size)
    items = [UserOut.model_validate(UserDoc.model_validate(doc).to_api()) for doc in raw]
    return Page.build(items, total, params)


@router.post(
    "",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account with any role (admin)",
)
async def create_user(
    payload: UserCreate,
    request: Request,
    admin: UserDoc = Depends(require_admin),
    database=Depends(get_database),
) -> UserOut:
    """Admin-only account creation.

    The public `POST /auth/register` signup can only ever make a
    `health_worker`; this is the only way to create an `admin` (or a
    deactivated account) from the API.
    """
    document = await insert_user(
        database,
        UserDoc(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            role=payload.role,
            is_active=payload.is_active,
        ),
    )
    await audit_from_request(
        request,
        database,
        actor_id=admin.id,
        actor_email=admin.email,
        action="user.create",
        resource_type=ResourceType.USER,
        resource_id=str(document.id),
        detail={"email": document.email, "role": str(document.role)},
    )
    return UserOut.model_validate(document.to_api())


@router.patch("/{user_id}", response_model=UserOut, summary="Update an account (admin)")
async def update_user(
    user_id: str,
    payload: UserUpdate,
    request: Request,
    admin: UserDoc = Depends(require_admin),
    database=Depends(get_database),
) -> UserOut:
    """Partial update: name, password, role or active flag.

    Self-lockout guards: an admin cannot demote or deactivate themselves, so
    the instance can never be left without a usable administrator.
    """
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)

    target = await database.users.find_one({"_id": ObjectId(user_id)})
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            # 422: starlette deprecated its HTTP_422_* alias
            status_code=422,
            detail="No fields to update",
        )
    # `model_dump` keeps enum members; Mongo wants their plain values.
    if isinstance(changes.get("role"), UserRole):
        changes["role"] = changes["role"].value

    is_self = target["_id"] == admin.id
    if is_self and ("role" in changes or "is_active" in changes):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=SELF_LOCKOUT)

    update: dict = {"updated_at": utcnow()}
    if "full_name" in changes and changes["full_name"] is not None:
        update["full_name"] = changes["full_name"]
    if changes.get("password"):
        update["password_hash"] = hash_password(changes["password"])
    if changes.get("role") is not None:
        update["role"] = changes["role"]
    if changes.get("is_active") is not None:
        update["is_active"] = bool(changes["is_active"])

    await database.users.update_one({"_id": target["_id"]}, {"$set": update})

    # Never log the password itself - only that one was rotated.
    detail = {k: v for k, v in changes.items() if k != "password"}
    if "password" in changes:
        detail["password_changed"] = True
    await audit_from_request(
        request,
        database,
        actor_id=admin.id,
        actor_email=admin.email,
        action="user.update",
        resource_type=ResourceType.USER,
        resource_id=str(target["_id"]),
        detail=detail,
    )

    refreshed = await database.users.find_one({"_id": target["_id"]})
    return UserOut.model_validate(UserDoc.model_validate(refreshed).to_api())
