"""Audit trail: every mutation and login attempt must leave a trace."""
from __future__ import annotations

import json

import pytest
from conftest import ADMIN_EMAIL, ADMIN_PASSWORD, API_PREFIX, bearer

pytestmark = pytest.mark.integration

AUDIT = f"{API_PREFIX}/audit-logs"
PATIENTS = f"{API_PREFIX}/patients"


async def fetch(client, accounts, **params) -> dict:
    query = "&".join(f"{key}={value}" for key, value in params.items())
    suffix = f"?{query}" if query else ""
    response = await client.get(
        f"{AUDIT}{suffix}", headers=bearer(accounts.admin.token)
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_successful_login_is_audited(client, accounts):
    body = await fetch(client, accounts, action="auth.login", status="success")
    assert body["total"] >= 2  # the fixture performs one login per account

    entry = next(
        item for item in body["items"] if item["actor_email"] == ADMIN_EMAIL
    )
    assert entry["status"] == "success"
    assert entry["resource_type"] == "auth"
    assert entry["actor_id"] == str(accounts.admin.user.id)
    assert entry["user_agent"] is None or isinstance(entry["user_agent"], str)
    assert entry["ts"] is not None


async def test_failed_login_is_audited_with_a_reason(client, accounts):
    await client.post(
        f"{API_PREFIX}/auth/login",
        json={"email": ADMIN_EMAIL, "password": "wrong-password"},
    )
    await client.post(
        f"{API_PREFIX}/auth/login",
        json={"email": "ghost@example.com", "password": "whatever"},
    )

    failures = await fetch(client, accounts, action="auth.login", status="failure")
    reasons = {
        item["detail"]["reason"]: item for item in failures["items"] if item["detail"]
    }
    assert "bad_password" in reasons
    assert reasons["bad_password"]["actor_email"] == ADMIN_EMAIL

    assert "unknown_email" in reasons
    assert reasons["unknown_email"]["actor_email"] == "ghost@example.com"
    assert reasons["unknown_email"]["actor_id"] is None


async def test_patient_mutations_are_audited(client, accounts):
    created = await client.post(
        PATIENTS,
        json={
            "full_name": "Audited Patient",
            "date_of_birth": "1985-08-08",
            "sex": "female",
        },
        headers=bearer(accounts.worker.token),
    )
    assert created.status_code == 201, created.text
    code = created.json()["patient_id"]

    await client.patch(
        f"{PATIENTS}/{code}", json={"phone": "+91 91111 22222"}, headers=bearer(accounts.worker.token)
    )
    await client.delete(f"{PATIENTS}/{code}", headers=bearer(accounts.worker.token))

    body = await fetch(client, accounts, resource_type="patient")
    actions = [item["action"] for item in body["items"]]
    # All three mutations traced (order compared as a set: Mongo timestamps
    # only have millisecond precision, so consecutive writes may tie).
    assert len(actions) == 3
    assert sorted(actions) == ["patient.create", "patient.delete", "patient.update"]

    for item in body["items"]:
        assert item["resource_id"] == code
        assert item["actor_email"] == accounts.worker.email
        assert item["actor_id"] == str(accounts.worker.user.id)
        assert item["status"] == "success"


async def test_update_audit_lists_changed_fields_but_never_values(client, accounts):
    created = await client.post(
        PATIENTS,
        json={"full_name": "Field Audit", "date_of_birth": "1992-02-02"},
        headers=bearer(accounts.worker.token),
    )
    code = created.json()["patient_id"]
    await client.patch(
        f"{PATIENTS}/{code}", json={"phone": "+91 95555 55555"}, headers=bearer(accounts.worker.token)
    )

    body = await fetch(client, accounts, action="patient.update")
    entry = body["items"][0]
    assert entry["detail"] == {"fields": ["phone"]}
    # Only field *names* are stored - not the values themselves.
    assert "95555" not in json.dumps(entry["detail"])


async def test_user_creation_is_audited(client, accounts):
    response = await client.post(
        f"{API_PREFIX}/auth/register",
        json={
            "email": "audited@example.com",
            "password": "SuperSecret123",
            "full_name": "Audited Account",
            "role": "health_worker",
        },
        headers=bearer(accounts.admin.token),
    )
    assert response.status_code == 201, response.text
    created_id = response.json()["id"]

    body = await fetch(client, accounts, action="user.create")
    assert body["total"] == 1
    entry = body["items"][0]
    assert entry["resource_id"] == created_id
    assert entry["detail"]["email"] == "audited@example.com"
    assert entry["detail"]["role"] == "health_worker"
    # The password must not appear anywhere in the trail.
    assert "SuperSecret123" not in json.dumps(entry)


async def test_password_rotation_is_audited_without_the_password(client, accounts):
    response = await client.patch(
        f"{API_PREFIX}/users/{accounts.worker.user.id}",
        json={"password": "RotatedPass123"},
        headers=bearer(accounts.admin.token),
    )
    assert response.status_code == 200, response.text

    body = await fetch(client, accounts, action="user.update")
    entry = body["items"][0]
    assert entry["detail"] == {"password_changed": True}
    assert "RotatedPass123" not in json.dumps(body)

    # The new password actually works.
    login = await client.post(
        f"{API_PREFIX}/auth/login",
        json={"email": accounts.worker.email, "password": "RotatedPass123"},
    )
    assert login.status_code == 200


async def test_no_audit_entry_contains_a_stored_password(client, db, accounts):
    """Belt and braces: scan the whole trail for any credential material."""
    docs = await db.audit_logs.find({}).to_list(length=1000)
    assert docs, "expected audit entries"
    blob = json.dumps(docs, default=str)
    assert ADMIN_PASSWORD not in blob
    assert accounts.worker.password not in blob
    assert "password_hash" not in blob


async def test_audit_is_newest_first_and_filterable(client, accounts):
    body = await fetch(client, accounts)
    timestamps = [item["ts"] for item in body["items"]]
    assert timestamps == sorted(timestamps, reverse=True)

    logins = await fetch(client, accounts, action="auth.login")
    assert logins["total"] >= 2
    assert all(item["action"] == "auth.login" for item in logins["items"])

    by_actor = await fetch(client, accounts, actor_id=str(accounts.worker.user.id))
    assert by_actor["total"] >= 1
    assert all(
        item["actor_id"] == str(accounts.worker.user.id) for item in by_actor["items"]
    )


async def test_audit_respects_pagination(client, accounts):
    body = await fetch(client, accounts, page=1, size=1)
    assert len(body["items"]) == 1
    assert body["size"] == 1
    assert body["pages"] == body["total"]
