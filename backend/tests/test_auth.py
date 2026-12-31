"""Authentication: login, token handling, registration, /me.

These tests exercise the full HTTP surface against a real MongoDB (the
`db` fixture skips the whole file when none is reachable).
"""
from __future__ import annotations

import pytest

from app.core.security import create_access_token
from conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    API_PREFIX,
    WORKER_EMAIL,
    WORKER_PASSWORD,
    bearer,
    insert_user,
)

pytestmark = pytest.mark.integration

AUTH = f"{API_PREFIX}/auth"


async def test_login_returns_token_and_safe_user(client, accounts):
    response = await client.post(
        f"{AUTH}/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert len(body["access_token"]) > 50

    user = body["user"]
    assert user["email"] == ADMIN_EMAIL
    assert user["role"] == "admin"
    assert user["is_active"] is True
    assert user["last_login_at"] is not None
    # No credential material may ever leave the API.
    assert "password" not in user
    assert "password_hash" not in user


async def test_login_is_case_insensitive_on_email(client, accounts):
    response = await client.post(
        f"{AUTH}/login",
        json={"email": ADMIN_EMAIL.upper(), "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200, response.text


async def test_login_wrong_password_is_401_with_generic_detail(client, accounts):
    response = await client.post(
        f"{AUTH}/login", json={"email": ADMIN_EMAIL, "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


async def test_login_unknown_email_is_indistinguishable(client, accounts):
    unknown = await client.post(
        f"{AUTH}/login", json={"email": "nobody@example.com", "password": "whatever123"}
    )
    wrong_pw = await client.post(
        f"{AUTH}/login", json={"email": ADMIN_EMAIL, "password": "whatever123"}
    )
    assert unknown.status_code == wrong_pw.status_code == 401
    # Identical body: an attacker cannot enumerate accounts from the response.
    assert unknown.json() == wrong_pw.json()


async def test_login_with_deactivated_account_is_403(client, db, accounts):
    await db.users.update_one({"email": ADMIN_EMAIL}, {"$set": {"is_active": False}})
    response = await client.post(
        f"{AUTH}/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 403
    assert "deactivated" in response.json()["detail"].lower()


async def test_login_rejects_malformed_body(client, accounts):
    response = await client.post(f"{AUTH}/login", json={"email": "not-an-email"})
    assert response.status_code == 422


async def test_login_persists_last_login_at(client, db, accounts):
    before = await db.users.find_one({"email": ADMIN_EMAIL})
    response = await client.post(
        f"{AUTH}/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 200
    after = await db.users.find_one({"email": ADMIN_EMAIL})
    assert after["last_login_at"] is not None
    assert after["last_login_at"] >= before["last_login_at"] or before["last_login_at"] is None


async def test_me_returns_current_user(client, accounts):
    response = await client.get(f"{AUTH}/me", headers=bearer(accounts.worker.token))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["email"] == WORKER_EMAIL
    assert body["role"] == "health_worker"
    assert "password_hash" not in body


async def test_me_requires_authentication(client, accounts):
    anonymous = await client.get(f"{AUTH}/me")
    assert anonymous.status_code == 401

    garbage = await client.get(f"{AUTH}/me", headers=bearer("not.a.token"))
    assert garbage.status_code == 401


async def test_me_rejects_token_signed_with_another_secret(client, accounts):
    from jose import jwt

    from app.core.config import settings

    forged = jwt.encode(
        {"sub": str(accounts.admin.user.id), "role": "admin", "type": "access"},
        "some-other-secret",
        algorithm=settings.jwt_algorithm,
    )
    response = await client.get(f"{AUTH}/me", headers=bearer(forged))
    assert response.status_code == 401


async def test_me_rejects_expired_token(client, accounts):
    expired = create_access_token(
        user_id=str(accounts.admin.user.id), role="admin", expires_minutes=-5
    )
    response = await client.get(f"{AUTH}/me", headers=bearer(expired))
    assert response.status_code == 401


async def test_me_rejects_token_of_deleted_user(client, db, accounts):
    token = create_access_token(
        user_id=str(accounts.worker.user.id), role="health_worker"
    )
    await db.users.delete_one({"_id": accounts.worker.user.id})
    response = await client.get(f"{AUTH}/me", headers=bearer(token))
    assert response.status_code == 401


async def test_me_rejects_token_of_deactivated_user(client, db, accounts):
    token = accounts.worker.token
    await db.users.update_one({"_id": accounts.worker.user.id}, {"$set": {"is_active": False}})
    response = await client.get(f"{AUTH}/me", headers=bearer(token))
    assert response.status_code == 403


async def test_signup_is_public_and_creates_a_health_worker(client):
    """POST /auth/register needs no token and can never mint an admin."""
    payload = {
        "email": "selfserve@example.com",
        "password": "StrongPass123",
        "full_name": "Self Serve",
    }
    response = await client.post(f"{AUTH}/register", json=payload)  # anonymous
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["role"] == "health_worker"
    assert body["is_active"] is True
    assert "password_hash" not in body

    # ...and the new account can sign in straight away.
    login = await client.post(
        f"{AUTH}/login", json={"email": payload["email"], "password": payload["password"]}
    )
    assert login.status_code == 200, login.text
    assert login.json()["user"]["role"] == "health_worker"


async def test_signup_cannot_smuggle_a_role(client, db):
    """`role` / `is_active` are not part of the signup schema -> 422, no account."""
    payload = {
        "email": "sneaky@example.com",
        "password": "StrongPass123",
        "full_name": "Sneaky Person",
        "role": "admin",
        "is_active": False,
    }
    response = await client.post(f"{AUTH}/register", json=payload)
    assert response.status_code == 422, response.text
    assert await db.users.find_one({"email": "sneaky@example.com"}) is None


async def test_admin_can_create_accounts_with_any_role(client, accounts):
    """POST /users is the only way to mint an admin."""
    payload = {
        "email": "second.admin@example.com",
        "password": "StrongPass123",
        "full_name": "Second Admin",
        "role": "admin",
    }
    created = await client.post(
        f"{API_PREFIX}/users", json=payload, headers=bearer(accounts.admin.token)
    )
    assert created.status_code == 201, created.text
    assert created.json()["role"] == "admin"
    assert "password_hash" not in created.json()

    login = await client.post(
        f"{AUTH}/login", json={"email": payload["email"], "password": payload["password"]}
    )
    assert login.status_code == 200, login.text
    assert login.json()["user"]["role"] == "admin"


async def test_register_duplicate_email_is_409(client, accounts):
    payload = {
        "email": ADMIN_EMAIL,
        "password": "StrongPass123",
        "full_name": "Impostor",
    }
    response = await client.post(f"{AUTH}/register", json=payload)
    assert response.status_code == 409


async def test_register_rejects_weak_password(client):
    payload = {
        "email": "weak@example.com",
        "password": "short",
        "full_name": "Weak Password",
    }
    response = await client.post(f"{AUTH}/register", json=payload)
    assert response.status_code == 422


async def test_register_rejects_reserved_domain(client):
    payload = {
        "email": "someone@localhost.local",
        "password": "StrongPass123",
        "full_name": "Local User",
    }
    response = await client.post(f"{AUTH}/register", json=payload)
    assert response.status_code == 422


async def test_inserted_user_password_is_hashed_not_stored(client, db, accounts):
    await insert_user(
        db, email="hashed@example.com", password="PlainSecret123", role="health_worker"
    )
    raw = await db.users.find_one({"email": "hashed@example.com"})
    assert raw["password_hash"] != "PlainSecret123"
    assert raw["password_hash"].startswith("$2b$")

    login = await client.post(
        f"{AUTH}/login", json={"email": "hashed@example.com", "password": "PlainSecret123"}
    )
    assert login.status_code == 200
