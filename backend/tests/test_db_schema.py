"""Schema validators + indexes enforced by MongoDB itself.

Requires a running MongoDB (`docker compose up -d mongo`); skipped otherwise.
"""
from datetime import datetime, timezone

import pytest
from bson import ObjectId
from pymongo import ASCENDING, TEXT
from pymongo.errors import DuplicateKeyError, WriteError

from app.models import PatientDoc, ScreeningDoc, UserDoc, UserRole

pytestmark = pytest.mark.integration

NOW = datetime.now(timezone.utc)


def _raw_user(**overrides) -> dict:
    doc = {
        "email": "worker@clinic.org",
        "full_name": "Health Worker",
        "password_hash": "$2b$12$" + "x" * 54,
        "role": "health_worker",
        "is_active": True,
        "last_login_at": None,
        "created_at": NOW,
        "updated_at": NOW,
    }
    doc.update(overrides)
    return doc


# --------------------------------------------------------------------------- #
# validators
# --------------------------------------------------------------------------- #
async def test_valid_user_document_is_accepted(db):
    user = UserDoc(email="Admin@Clinic.org", full_name="Site Admin",
                   password_hash="$2b$12$" + "x" * 54, role=UserRole.ADMIN)
    result = await db.users.insert_one(user.to_mongo())
    stored = await db.users.find_one({"_id": result.inserted_id})
    assert stored["email"] == "admin@clinic.org"
    assert isinstance(stored["_id"], ObjectId)


async def test_duplicate_email_is_rejected_by_unique_index(db):
    await db.users.insert_one(_raw_user())
    with pytest.raises(DuplicateKeyError):
        await db.users.insert_one(_raw_user(email="worker@clinic.org"))


async def test_user_missing_required_field_is_rejected(db):
    broken = _raw_user()
    broken.pop("role")
    with pytest.raises(WriteError) as exc:
        await db.users.insert_one(broken)
    assert exc.value.code == 121


async def test_user_with_unknown_role_is_rejected(db):
    with pytest.raises(WriteError) as exc:
        await db.users.insert_one(_raw_user(role="superuser"))
    assert exc.value.code == 121


async def test_user_with_extra_field_is_rejected(db):
    with pytest.raises(WriteError) as exc:
        await db.users.insert_one(_raw_user(is_superuser=True))
    assert exc.value.code == 121


async def test_patient_with_invalid_enum_is_rejected_by_db(db):
    # Pydantic refuses it up-front...
    with pytest.raises(Exception):
        PatientDoc(
            patient_id="PAT-000777",
            full_name="Demo Person",
            date_of_birth="1985-11-20",
            sex="robot",
            created_by=ObjectId(),
        )

    # ...and the database must refuse raw writes that bypass Pydantic too.
    with pytest.raises(WriteError) as exc:
        await db.patients.insert_one(
            {
                "patient_id": "PAT-000778",
                "full_name": "Demo Person",
                "date_of_birth": NOW,
                "sex": "robot",
                "is_active": True,
                "created_by": ObjectId(),
                "created_at": NOW,
                "updated_at": NOW,
            }
        )
    assert exc.value.code == 121


async def test_screening_status_enum_is_enforced_by_db(db):
    """`status` is a closed set - raw writes cannot invent new states."""
    with pytest.raises(WriteError) as exc:
        await db.screenings.insert_one(
            {
                "type": "dr",
                "patient_id": ObjectId(),
                "status": "done",
                "created_by": ObjectId(),
                "created_at": NOW,
                "updated_at": NOW,
            }
        )
    assert exc.value.code == 121


async def test_dr_and_ecg_results_are_distinguished_by_kind(db):
    base = {
        "patient_id": ObjectId(),
        "status": "completed",
        "created_by": ObjectId(),
        "created_at": NOW,
        "updated_at": NOW,
    }
    ok_dr = {**base, "type": "dr",
             "result": {"kind": "dr", "grade": 3, "confidence": 0.9,
                        "model_version": "effb4-v1"}}
    ok_ecg = {**base, "type": "ecg",
              "result": {"kind": "ecg", "counts": {"N": 10}, "total_beats": 10,
                         "flagged": [], "flagged_total": 0, "model_version": "cnn-v1"}}
    await db.screenings.insert_one(ok_dr)
    await db.screenings.insert_one(ok_ecg)

    # an ecg result stored on a dr screening must fail (discriminator enforced)
    with pytest.raises(WriteError) as exc:
        await db.screenings.insert_one({**base, "type": "dr", "result": ok_ecg["result"]})
    assert exc.value.code == 121


async def test_audit_log_pattern_is_enforced(db):
    with pytest.raises(WriteError) as exc:
        await db.audit_logs.insert_one(
            {
                "actor_email": "admin@clinic.org",
                "action": "PatientCreated",
                "resource_type": "patient",
                "status": "success",
                "ts": NOW,
            }
        )
    assert exc.value.code == 121


# --------------------------------------------------------------------------- #
# indexes
# --------------------------------------------------------------------------- #
async def test_email_index_is_unique(db):
    indexes = await db.users.index_information()
    assert indexes["uniq_users_email"]["key"] == [("email", ASCENDING)]
    assert indexes["uniq_users_email"]["unique"] is True


async def test_patient_code_index_is_unique(db):
    indexes = await db.patients.index_information()
    assert indexes["uniq_patients_patient_id"]["unique"] is True
    assert indexes["idx_patients_owner_created"]["key"] == [
        ("created_by", ASCENDING),
        ("created_at", -1),
    ]


async def test_patient_text_index_supports_search(db):
    indexes = await db.patients.index_information()
    text = indexes["txt_patients_search"]
    assert text["key"][0][1] == TEXT
    assert text["weights"] == {"full_name": 10, "patient_id": 5}


async def test_screening_history_index_exists(db):
    indexes = await db.screenings.index_information()
    assert indexes["idx_screenings_patient_created"]["key"] == [
        ("patient_id", ASCENDING),
        ("created_at", -1),
    ]


async def test_audit_indexes_exist(db):
    indexes = await db.audit_logs.index_information()
    assert indexes["idx_audit_actor_ts"]["key"] == [("actor_id", ASCENDING), ("ts", -1)]
    assert indexes["idx_audit_ts"]["key"] == [("ts", -1)]


async def test_indexes_are_idempotent(db):
    from app.db.indexes import create_indexes

    await create_indexes(db)
    await create_indexes(db)  # second run must not raise
    assert "uniq_users_email" in await db.users.index_information()
