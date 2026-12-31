"""Authentication: login, public signup, current user."""
from __future__ import annotations

import logging
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.schemas import LoginRequest, SignupRequest, TokenResponse, UserOut
from app.core.config import settings
from app.core.deps import ACCOUNT_DISABLED, get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.db.mongo import get_database
from app.models.audit import AuditStatus, ResourceType
from app.models.common import utcnow
from app.models.user import UserDoc, UserRole
from app.services.accounts import insert_user
from app.services.audit import audit_from_request

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

INVALID_CREDENTIALS = "Invalid email or password"


@lru_cache(maxsize=1)
def _decoy_hash() -> str:
    """A real bcrypt hash used to equalise timing on unknown emails.

    Without it, a 401 that returns instantly for unknown accounts vs ~0.35 s
    for known ones lets an attacker enumerate registered addresses.
    """
    return hash_password("timing-equalisation-decoy")


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Exchange credentials for a bearer token",
)
async def login(
    payload: LoginRequest,
    request: Request,
    database=Depends(get_database),
) -> TokenResponse:
    """Verify credentials and issue a JWT.

    * unknown email / wrong password -> 401 (identical response, identical timing)
    * deactivated account            -> 403
    * every attempt is written to `audit_logs`
    """
    email = str(payload.email).strip().lower()
    user = await database.users.find_one({"email": email})

    if user is None:
        verify_password(payload.password, _decoy_hash())  # timing equalisation
        await audit_from_request(
            request,
            database,
            actor_id=None,
            actor_email=email,
            action="auth.login",
            resource_type=ResourceType.AUTH,
            status=AuditStatus.FAILURE,
            detail={"reason": "unknown_email"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS,
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(payload.password, user.get("password_hash", "")):
        await audit_from_request(
            request,
            database,
            actor_id=user.get("_id"),
            actor_email=email,
            action="auth.login",
            resource_type=ResourceType.AUTH,
            status=AuditStatus.FAILURE,
            detail={"reason": "bad_password"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS,
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.get("is_active", False):
        await audit_from_request(
            request,
            database,
            actor_id=user.get("_id"),
            actor_email=email,
            action="auth.login",
            resource_type=ResourceType.AUTH,
            status=AuditStatus.FAILURE,
            detail={"reason": "account_disabled"},
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=ACCOUNT_DISABLED)

    document = UserDoc.model_validate(user)
    token = create_access_token(user_id=str(document.id), role=str(document.role))
    # Mongo stores milliseconds; round so the response matches a later read.
    now = utcnow()
    login_time = now.replace(microsecond=(now.microsecond // 1000) * 1000)
    await database.users.update_one(
        {"_id": document.id},
        {"$set": {"last_login_at": login_time, "updated_at": login_time}},
    )
    document.last_login_at = login_time  # reflect the write in the response
    await audit_from_request(
        request,
        database,
        actor_id=document.id,
        actor_email=document.email,
        action="auth.login",
        resource_type=ResourceType.AUTH,
        resource_id=str(document.id),
        status=AuditStatus.SUCCESS,
    )
    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_expire_minutes * 60,
        user=UserOut.model_validate(document.to_api()),
    )


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Sign up for a new account (public)",
)
async def register(
    payload: SignupRequest,
    request: Request,
    database=Depends(get_database),
) -> UserOut:
    """Public self-registration — **no token required**.

    Always creates an active `health_worker`: the request schema has no
    `role` field and rejects unknown keys, so a privilege-escalation attempt
    (`"role": "admin"`) fails with 422. Accounts with other roles are created
    by an administrator through `POST /users`.

    * duplicate email -> 409
    * the account is written to `audit_logs` as a self-signup
    """
    document = await insert_user(
        database,
        UserDoc(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            role=UserRole.HEALTH_WORKER,
            is_active=True,
        ),
    )

    await audit_from_request(
        request,
        database,
        actor_id=document.id,
        actor_email=document.email,
        action="user.create",
        resource_type=ResourceType.USER,
        resource_id=str(document.id),
        detail={
            "email": document.email,
            "role": str(document.role),
            "self_signup": True,
        },
    )
    return UserOut.model_validate(document.to_api())


@router.get("/me", response_model=UserOut, summary="Current authenticated user")
async def me(user: UserDoc = Depends(get_current_user)) -> UserOut:
    """Return the account behind the bearer token."""
    return UserOut.model_validate(user.to_api())
