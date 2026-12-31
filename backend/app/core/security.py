"""Password hashing and JWT issue/verify.

Design notes
------------
* bcrypt cost 12 (passlib default) - ~0.35 s per hash on this machine, which
  is a deliberate defence against offline cracking of a stolen database.
* Tokens are short-lived HS256 JWTs carrying `sub` (user id) + `role`, so
  authorisation checks do not need a database round trip for the *role*
  itself (the user record is still loaded to confirm the account is active).
* Nothing here reads a hard-coded secret: `settings.jwt_secret` comes from
  the environment.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# bcrypt has a 72-byte input limit; anything longer is silently truncated by
# the algorithm, so we reject oversized passwords up front instead.
MAX_PASSWORD_LENGTH = 72

# Work factor comes from settings (12 in prod, `BCRYPT_ROUNDS=4` in tests).
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__default_rounds=settings.bcrypt_rounds,
)


class TokenError(Exception):
    """Raised when a bearer token is missing, malformed, expired or forged."""


def hash_password(password: str) -> str:
    """Return a bcrypt hash for `password`."""
    if not password:
        raise ValueError("password must not be empty")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"password must be at most {MAX_PASSWORD_LENGTH} characters")
    return pwd_context.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Constant-ish time verification; never raises on bad input."""
    if not plain_password or not password_hash:
        return False
    try:
        return bool(pwd_context.verify(plain_password, password_hash))
    except (ValueError, TypeError):  # malformed stored hash
        return False


def create_access_token(
    *,
    user_id: str,
    role: str,
    expires_minutes: int | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Issue a signed access token."""
    now = datetime.now(timezone.utc)
    lifetime = expires_minutes if expires_minutes is not None else settings.jwt_expire_minutes
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role.value if hasattr(role, "value") else str(role),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=lifetime),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode + validate a token, returning its claims.

    Raises :class:`TokenError` for anything that is not a valid, unexpired,
    access-scoped token signed with our secret.
    """
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:  # expired, bad signature, malformed ...
        raise TokenError("invalid or expired token") from exc

    if payload.get("type") != "access":
        raise TokenError("wrong token type")
    if not payload.get("sub"):
        raise TokenError("token has no subject")
    return payload
