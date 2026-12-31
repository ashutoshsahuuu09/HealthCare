"""Account creation shared by public signup and admin user management."""
from __future__ import annotations

from fastapi import HTTPException, status
from pymongo.errors import DuplicateKeyError

from app.models.user import UserDoc

DUPLICATE_EMAIL = "An account with that email already exists"


async def insert_user(database, document: UserDoc) -> UserDoc:
    """Persist an account and return the stored copy.

    The unique index on `users.email` makes concurrent signups race; the loser
    surfaces as a 409 rather than a 500. The re-read also normalises Mongo's
    millisecond-precision timestamps so the response round-trips.
    """
    try:
        result = await database.users.insert_one(document.to_mongo())
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=DUPLICATE_EMAIL
        ) from exc

    document.id = result.inserted_id  # back-fill the generated _id
    stored = await database.users.find_one({"_id": document.id})
    return UserDoc.model_validate(stored)
