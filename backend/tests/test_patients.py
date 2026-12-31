"""Patient records: create, list/search, detail, update, soft delete, history."""
from __future__ import annotations

import re

import pytest
from conftest import API_PREFIX, bearer
from bson import ObjectId

from app.models.screening import ScreeningDoc

pytestmark = pytest.mark.integration

PATIENTS = f"{API_PREFIX}/patients"

AUTO_CODE = re.compile(r"^PAT-[A-Z2-9]{8}$")


def payload(**overrides) -> dict:
    base = {
        "full_name": "Asha Kumar",
        "date_of_birth": "1990-05-04",
        "sex": "female",
        "phone": "+91 98765 43210",
        "notes": "synthetic demo record",
    }
    base.update(overrides)
    return base


async def create(client, accounts, **overrides) -> dict:
    response = await client.post(
        PATIENTS, json=payload(**overrides), headers=bearer(accounts.worker.token)
    )
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# create
# --------------------------------------------------------------------------- #
async def test_create_generates_unique_code(client, accounts):
    body = await create(client, accounts)
    assert AUTO_CODE.match(body["patient_id"]), body["patient_id"]
    assert re.fullmatch(r"[0-9a-f]{24}", body["id"])
    assert body["date_of_birth"] == "1990-05-04"  # serialised as YYYY-MM-DD
    assert body["sex"] == "female"
    assert body["is_active"] is True
    assert body["created_by"] == str(accounts.worker.user.id)

    other = await create(client, accounts, full_name="Someone Else")
    assert other["patient_id"] != body["patient_id"]


async def test_create_with_explicit_code(client, accounts):
    body = await create(client, accounts, patient_id="PAT-MANUAL01")
    assert body["patient_id"] == "PAT-MANUAL01"


async def test_create_duplicate_code_is_409(client, accounts):
    await create(client, accounts, patient_id="PAT-DUP1234")
    response = await client.post(
        PATIENTS, json=payload(patient_id="PAT-DUP1234"), headers=bearer(accounts.worker.token)
    )
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


async def test_create_rejects_future_date_of_birth(client, accounts):
    response = await client.post(
        PATIENTS, json=payload(date_of_birth="2999-01-01"), headers=bearer(accounts.worker.token)
    )
    assert response.status_code == 422


async def test_create_rejects_bad_phone(client, accounts):
    response = await client.post(
        PATIENTS, json=payload(phone="call-me"), headers=bearer(accounts.worker.token)
    )
    assert response.status_code == 422


async def test_create_rejects_short_name(client, accounts):
    response = await client.post(
        PATIENTS, json=payload(full_name="A"), headers=bearer(accounts.worker.token)
    )
    assert response.status_code == 422


async def test_create_normalises_name(client, accounts):
    shouting = await create(client, accounts, full_name="   RAJ   KUMAR   ")
    assert shouting["full_name"] == "Raj Kumar"

    upper = await create(client, accounts, full_name="PRIYA SHARMA")
    assert upper["full_name"] == "Priya Sharma"


async def test_create_requires_authentication(client, accounts):
    response = await client.post(PATIENTS, json=payload())
    assert response.status_code == 401


# --------------------------------------------------------------------------- #
# list / search
# --------------------------------------------------------------------------- #
async def test_list_returns_pagination_envelope(client, accounts):
    for index in range(3):
        await create(client, accounts, full_name=f"Patient Number {index}")

    response = await client.get(PATIENTS, headers=bearer(accounts.worker.token))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["size"] == 20
    assert body["pages"] == 1
    assert len(body["items"]) == 3
    # Newest first.
    names = [item["full_name"] for item in body["items"]]
    assert names[0] == "Patient Number 2"


async def test_list_paginates(client, accounts):
    for index in range(5):
        await create(client, accounts, full_name=f"Paginated {index}")

    first = (
        await client.get(
            f"{PATIENTS}?page=1&size=2", headers=bearer(accounts.worker.token)
        )
    ).json()
    second = (
        await client.get(
            f"{PATIENTS}?page=2&size=2", headers=bearer(accounts.worker.token)
        )
    ).json()

    assert first["total"] == 5 and first["pages"] == 3
    assert len(first["items"]) == 2 and len(second["items"]) == 2
    assert {item["patient_id"] for item in first["items"]}.isdisjoint(
        item["patient_id"] for item in second["items"]
    )


async def test_list_filters_by_sex_and_active_flag(client, accounts):
    await create(client, accounts, full_name="Female One", sex="female")
    await create(client, accounts, full_name="Male One", sex="male")
    deleted = await create(client, accounts, full_name="Inactive One", sex="unknown")
    await client.delete(
        f"{PATIENTS}/{deleted['patient_id']}", headers=bearer(accounts.worker.token)
    )

    females = (
        await client.get(f"{PATIENTS}?sex=female", headers=bearer(accounts.worker.token))
    ).json()
    assert females["total"] == 1
    assert females["items"][0]["full_name"] == "Female One"

    active = (
        await client.get(f"{PATIENTS}?is_active=true", headers=bearer(accounts.worker.token))
    ).json()
    assert active["total"] == 2

    inactive = (
        await client.get(f"{PATIENTS}?is_active=false", headers=bearer(accounts.worker.token))
    ).json()
    assert inactive["total"] == 1
    assert inactive["items"][0]["patient_id"] == deleted["patient_id"]


async def test_search_by_name_and_code(client, accounts):
    await create(client, accounts, full_name="Kamala Sharma")
    await create(client, accounts, full_name="Ravi Verma", patient_id="PAT-SEARCH01")

    by_name = (
        await client.get(f"{PATIENTS}?q=kamala", headers=bearer(accounts.worker.token))
    ).json()
    assert by_name["total"] == 1
    assert by_name["items"][0]["full_name"] == "Kamala Sharma"

    by_code = (
        await client.get(f"{PATIENTS}?q=SEARCH01", headers=bearer(accounts.worker.token))
    ).json()
    assert by_code["total"] == 1
    assert by_code["items"][0]["patient_id"] == "PAT-SEARCH01"

    no_match = (
        await client.get(f"{PATIENTS}?q=zzzzzz", headers=bearer(accounts.worker.token))
    ).json()
    assert no_match["total"] == 0
    assert no_match["items"] == []


# --------------------------------------------------------------------------- #
# detail / update / delete
# --------------------------------------------------------------------------- #
async def test_get_patient_by_code(client, accounts):
    created = await create(client, accounts)
    response = await client.get(
        f"{PATIENTS}/{created['patient_id']}", headers=bearer(accounts.worker.token)
    )
    assert response.status_code == 200, response.text
    assert response.json() == created


async def test_get_unknown_patient_is_404(client, accounts):
    response = await client.get(
        f"{PATIENTS}/PAT-DOESNOT1", headers=bearer(accounts.worker.token)
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Patient not found"


async def test_patch_updates_fields(client, accounts):
    created = await create(client, accounts)
    response = await client.patch(
        f"{PATIENTS}/{created['patient_id']}",
        json={"phone": "+91 90000 11111", "sex": "other"},
        headers=bearer(accounts.worker.token),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["phone"] == "+91 90000 11111"
    assert body["sex"] == "other"
    assert body["full_name"] == created["full_name"]  # untouched
    assert body["updated_at"] >= created["updated_at"]


async def test_patch_without_fields_is_422(client, accounts):
    created = await create(client, accounts)
    response = await client.patch(
        f"{PATIENTS}/{created['patient_id']}",
        json={},
        headers=bearer(accounts.worker.token),
    )
    assert response.status_code == 422


async def test_patch_rejects_invalid_values(client, accounts):
    created = await create(client, accounts)
    response = await client.patch(
        f"{PATIENTS}/{created['patient_id']}",
        json={"date_of_birth": "2099-12-31"},
        headers=bearer(accounts.worker.token),
    )
    assert response.status_code == 422


async def test_delete_is_a_soft_delete(client, accounts, db):
    created = await create(client, accounts)
    response = await client.delete(
        f"{PATIENTS}/{created['patient_id']}", headers=bearer(accounts.worker.token)
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_active"] is False

    # The record still exists (soft delete), it is just inactive now.
    raw = await db.patients.find_one({"patient_id": created["patient_id"]})
    assert raw is not None
    assert raw["is_active"] is False

    # Deleting again is idempotent.
    again = await client.delete(
        f"{PATIENTS}/{created['patient_id']}", headers=bearer(accounts.worker.token)
    )
    assert again.status_code == 200
    assert again.json()["is_active"] is False


async def test_screening_history_starts_empty(client, accounts):
    created = await create(client, accounts)
    response = await client.get(
        f"{PATIENTS}/{created['patient_id']}/screenings",
        headers=bearer(accounts.worker.token),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 0
    assert body["items"] == []


async def test_screening_history_lists_recorded_screenings(client, accounts, db):
    created = await create(client, accounts)
    patient_oid = ObjectId(created["id"])
    for kind in ("dr", "ecg"):
        await db.screenings.insert_one(
            ScreeningDoc(
                type=kind,
                patient_id=patient_oid,
                created_by=accounts.worker.user.id,
            ).to_mongo()
        )

    response = await client.get(
        f"{PATIENTS}/{created['patient_id']}/screenings",
        headers=bearer(accounts.worker.token),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2
    assert {item["type"] for item in body["items"]} == {"dr", "ecg"}
    # The summary must not expose internal file references before phase 5.
    assert all("result" not in item for item in body["items"])
