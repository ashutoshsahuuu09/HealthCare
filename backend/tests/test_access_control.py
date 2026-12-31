"""Role-based access control: admin vs health_worker, on every surface."""
from __future__ import annotations

import pytest
from conftest import API_PREFIX, bearer

pytestmark = pytest.mark.integration

PATIENTS = f"{API_PREFIX}/patients"
USERS = f"{API_PREFIX}/users"
AUDIT = f"{API_PREFIX}/audit-logs"


def payload(name: str, **overrides) -> dict:
    base = {
        "full_name": name,
        "date_of_birth": "1991-03-03",
        "sex": "unknown",
        "phone": "+91 98765 43210",
    }
    base.update(overrides)
    return base


async def make_patient(client, token: str, name: str) -> dict:
    response = await client.post(PATIENTS, json=payload(name), headers=bearer(token))
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# record visibility
# --------------------------------------------------------------------------- #
async def test_health_worker_sees_only_records_they_created(client, accounts):
    await make_patient(client, accounts.worker.token, "Worker Owned")
    await make_patient(client, accounts.admin.token, "Admin Owned")

    worker_view = (
        await client.get(PATIENTS, headers=bearer(accounts.worker.token))
    ).json()
    admin_view = (await client.get(PATIENTS, headers=bearer(accounts.admin.token))).json()

    assert worker_view["total"] == 1
    assert worker_view["items"][0]["full_name"] == "Worker Owned"
    assert admin_view["total"] == 2  # admin sees everything


async def test_worker_cannot_read_admins_record(client, accounts):
    admin_patient = await make_patient(client, accounts.admin.token, "Admin Owned")

    as_admin = await client.get(
        f"{PATIENTS}/{admin_patient['patient_id']}", headers=bearer(accounts.admin.token)
    )
    assert as_admin.status_code == 200  # proof the record exists

    as_worker = await client.get(
        f"{PATIENTS}/{admin_patient['patient_id']}", headers=bearer(accounts.worker.token)
    )
    # 404 (not 403): a 403 would confirm the code exists and allow enumeration.
    assert as_worker.status_code == 404
    assert as_worker.json()["detail"] == "Patient not found"


async def test_worker_cannot_modify_or_delete_admins_record(client, accounts):
    admin_patient = await make_patient(client, accounts.admin.token, "Admin Owned")
    code = admin_patient["patient_id"]

    patched = await client.patch(
        f"{PATIENTS}/{code}", json={"phone": "+91 90000 00000"}, headers=bearer(accounts.worker.token)
    )
    assert patched.status_code == 404

    deleted = await client.delete(f"{PATIENTS}/{code}", headers=bearer(accounts.worker.token))
    assert deleted.status_code == 404

    # ...and the record is untouched.
    untouched = await client.get(f"{PATIENTS}/{code}", headers=bearer(accounts.admin.token))
    assert untouched.status_code == 200
    assert untouched.json()["phone"] == admin_patient["phone"]
    assert untouched.json()["is_active"] is True


async def test_worker_cannot_read_admins_screening_history(client, accounts):
    admin_patient = await make_patient(client, accounts.admin.token, "Admin Owned")
    response = await client.get(
        f"{PATIENTS}/{admin_patient['patient_id']}/screenings",
        headers=bearer(accounts.worker.token),
    )
    assert response.status_code == 404


async def test_unknown_patient_code_is_404_for_everyone(client, accounts):
    for token in (accounts.admin.token, accounts.worker.token):
        response = await client.get(f"{PATIENTS}/PAT-NOPE999", headers=bearer(token))
        assert response.status_code == 404


# --------------------------------------------------------------------------- #
# account administration
# --------------------------------------------------------------------------- #
async def test_only_admin_can_list_users(client, accounts):
    admin_list = await client.get(USERS, headers=bearer(accounts.admin.token))
    assert admin_list.status_code == 200
    assert admin_list.json()["total"] == 2

    worker_list = await client.get(USERS, headers=bearer(accounts.worker.token))
    assert worker_list.status_code == 403

    anonymous = await client.get(USERS)
    assert anonymous.status_code == 401


async def test_only_admin_can_create_or_update_users(client, accounts, db):
    target = accounts.worker.user

    worker_attempt = await client.patch(
        f"{USERS}/{target.id}",
        json={"role": "admin"},
        headers=bearer(accounts.worker.token),
    )
    assert worker_attempt.status_code == 403

    # Role escalation was rejected: the database still says health_worker.
    raw = await db.users.find_one({"_id": target.id})
    assert raw["role"] == "health_worker"


async def test_admin_can_update_a_worker_account(client, accounts, db):
    response = await client.patch(
        f"{USERS}/{accounts.worker.user.id}",
        json={"full_name": "Renamed Worker"},
        headers=bearer(accounts.admin.token),
    )
    assert response.status_code == 200, response.text
    assert response.json()["full_name"] == "Renamed Worker"

    raw = await db.users.find_one({"_id": accounts.worker.user.id})
    assert raw["full_name"] == "Renamed Worker"


async def test_admin_cannot_demote_or_deactivate_themselves(client, accounts):
    demote = await client.patch(
        f"{USERS}/{accounts.admin.user.id}",
        json={"role": "health_worker"},
        headers=bearer(accounts.admin.token),
    )
    assert demote.status_code == 409

    deactivate = await client.patch(
        f"{USERS}/{accounts.admin.user.id}",
        json={"is_active": False},
        headers=bearer(accounts.admin.token),
    )
    assert deactivate.status_code == 409

    # The admin is still fully privileged afterwards.
    me = await client.get(f"{API_PREFIX}/auth/me", headers=bearer(accounts.admin.token))
    assert me.status_code == 200
    assert me.json()["role"] == "admin"
    assert me.json()["is_active"] is True


async def test_role_checks_use_the_database_not_the_token(client, accounts, db):
    """Promoting a user takes effect for their *existing* token immediately."""
    worker_token = accounts.worker.token

    denied = await client.get(USERS, headers=bearer(worker_token))
    assert denied.status_code == 403

    promoted = await client.patch(
        f"{USERS}/{accounts.worker.user.id}",
        json={"role": "admin"},
        headers=bearer(accounts.admin.token),
    )
    assert promoted.status_code == 200

    allowed = await client.get(USERS, headers=bearer(worker_token))
    assert allowed.status_code == 200  # same token, role re-read from the DB

    # Put the account back so other assertions stay independent.
    await db.users.update_one(
        {"_id": accounts.worker.user.id}, {"$set": {"role": "health_worker"}}
    )


async def test_admin_can_search_and_filter_users(client, accounts):
    created = await client.post(
        f"{API_PREFIX}/auth/register",
        json={
            "email": "searchable@example.com",
            "password": "StrongPass123",
            "full_name": "Searchable Person",
            "role": "health_worker",
        },
        headers=bearer(accounts.admin.token),
    )
    assert created.status_code == 201, created.text
    await client.patch(
        f"{USERS}/{created.json()['id']}",
        json={"is_active": False},
        headers=bearer(accounts.admin.token),
    )

    by_email = (
        await client.get(f"{USERS}?q=searchable", headers=bearer(accounts.admin.token))
    ).json()
    assert by_email["total"] == 1
    assert by_email["items"][0]["email"] == "searchable@example.com"

    by_name = (
        await client.get(f"{USERS}?q=Searchable", headers=bearer(accounts.admin.token))
    ).json()
    assert by_name["total"] == 1

    by_role = (
        await client.get(
            f"{USERS}?role=health_worker", headers=bearer(accounts.admin.token)
        )
    ).json()
    assert by_role["total"] == 2  # fixture worker + the new one

    inactive = (
        await client.get(f"{USERS}?is_active=false", headers=bearer(accounts.admin.token))
    ).json()
    assert inactive["total"] == 1
    assert inactive["items"][0]["email"] == "searchable@example.com"

    no_match = (
        await client.get(f"{USERS}?q=nobody-here", headers=bearer(accounts.admin.token))
    ).json()
    assert no_match["total"] == 0


async def test_deactivating_a_user_revokes_their_session(client, accounts, db):
    worker_token = accounts.worker.token
    assert (
        await client.get(f"{API_PREFIX}/auth/me", headers=bearer(worker_token))
    ).status_code == 200

    await client.patch(
        f"{USERS}/{accounts.worker.user.id}",
        json={"is_active": False},
        headers=bearer(accounts.admin.token),
    )

    revoked = await client.get(f"{API_PREFIX}/auth/me", headers=bearer(worker_token))
    assert revoked.status_code == 403

    relogin = await client.post(
        f"{API_PREFIX}/auth/login",
        json={"email": accounts.worker.email, "password": accounts.worker.password},
    )
    assert relogin.status_code == 403


# --------------------------------------------------------------------------- #
# audit trail
# --------------------------------------------------------------------------- #
async def test_only_admin_can_browse_audit_logs(client, accounts):
    admin = await client.get(AUDIT, headers=bearer(accounts.admin.token))
    assert admin.status_code == 200
    assert admin.json()["total"] >= 2  # at least the two fixture logins

    worker = await client.get(AUDIT, headers=bearer(accounts.worker.token))
    assert worker.status_code == 403

    anonymous = await client.get(AUDIT)
    assert anonymous.status_code == 401


async def test_audit_filters_reject_bad_actor_id(client, accounts):
    response = await client.get(
        f"{AUDIT}?actor_id=not-an-objectid", headers=bearer(accounts.admin.token)
    )
    assert response.status_code == 422
