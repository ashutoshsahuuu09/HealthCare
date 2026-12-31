"""FastAPI dependencies: authentication and role-based authorisation.

Every protected endpoint depends on :func:`get_current_user` (directly or via
one of the `require_*` shortcuts) so that access control is enforced
server-side in exactly one place.
"""
from __future__ import annotations

from bson import ObjectId
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import TokenError, decode_access_token
from app.db.mongo import get_database
from app.models.user import UserDoc, UserRole

# `auto_error=False` so a missing header yields our own 401 JSON body instead
# of FastAPI's default "Not authenticated" text-only response.
_bearer_scheme = HTTPBearer(auto_error=False)

UNAUTHENTICATED = "Not authenticated"
INVALID_TOKEN = "Invalid or expired token"
ACCOUNT_DISABLED = "Account is deactivated"
INSUFFICIENT_ROLE = "Your account does not have permission to perform this action"


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _forbidden(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    database=Depends(get_database),
) -> UserDoc:
    """Resolve the bearer token to an *active* user document.

    Order matters: token validity first (401), then account state (403), so a
    deactivated account cannot distinguish itself by probing.
    """
    if credentials is None or not credentials.credentials:
        raise _unauthorized(UNAUTHENTICATED)

    try:
        claims = decode_access_token(credentials.credentials)
    except TokenError as exc:
        raise _unauthorized(str(exc) or INVALID_TOKEN) from exc

    try:
        user_oid = ObjectId(claims["sub"])
    except Exception as exc:  # noqa: BLE001 - malformed subject claim
        raise _unauthorized(INVALID_TOKEN) from exc

    raw = await database.users.find_one({"_id": user_oid})
    if raw is None:
        raise _unauthorized(INVALID_TOKEN)

    user = UserDoc.model_validate(raw)
    if not user.is_active:
        raise _forbidden(ACCOUNT_DISABLED)
    request.state.user_id = str(user.id)
    request.state.user_email = user.email
    return user


def require_role(*roles: UserRole):
    """Dependency factory: current user must hold one of `roles` (403 otherwise)."""

    async def dependency(user: UserDoc = Depends(get_current_user)) -> UserDoc:
        if user.role not in roles:
            raise _forbidden(INSUFFICIENT_ROLE)
        return user

    return dependency


# Any signed-in, active account (both roles pass).
require_any_user = require_role(UserRole.ADMIN, UserRole.HEALTH_WORKER)
# Admin-only surfaces: account management and the audit trail.
require_admin = require_role(UserRole.ADMIN)
