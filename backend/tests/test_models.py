"""Pydantic model behaviour (no database required)."""
from datetime import datetime, timedelta, timezone

import pytest
from bson import ObjectId
from pydantic import ValidationError

from app.models import (
    AuditDoc,
    DRResult,
    ECGResult,
    PatientDoc,
    ScreeningDoc,
    Sex,
    UserDoc,
    UserRole,
    utcnow,
)


def _user(**overrides) -> UserDoc:
    payload = dict(
        email="  Jane.Doe@Example.COM ",
        full_name="Jane Doe",
        password_hash="$2b$12$" + "x" * 54,
        role=UserRole.ADMIN,
    )
    payload.update(overrides)
    return UserDoc(**payload)


def _patient(**overrides) -> PatientDoc:
    payload = dict(
        patient_id="PAT-000123",
        full_name="John Smith",
        date_of_birth="1990-05-04",
        sex=Sex.MALE,
        created_by=ObjectId(),
    )
    payload.update(overrides)
    return PatientDoc(**payload)


def _dr_screening(**overrides) -> ScreeningDoc:
    payload = dict(
        type="dr",
        patient_id=ObjectId(),
        created_by=ObjectId(),
        status="completed",
        result=DRResult(grade=2, confidence=0.87, class_probs=[0.01, 0.05, 0.87, 0.05, 0.02]),
    )
    payload.update(overrides)
    return ScreeningDoc(**payload)


# --------------------------------------------------------------------------- #
# users
# --------------------------------------------------------------------------- #
def test_user_email_is_normalised_and_lowercased():
    user = _user()
    assert user.email == "jane.doe@example.com"


def test_user_defaults_to_health_worker_role():
    user = UserDoc(
        email="worker@clinic.org",
        full_name="Health Worker",
        password_hash="$2b$12$" + "x" * 54,
    )
    assert user.role == UserRole.HEALTH_WORKER
    assert user.is_active is True


def test_user_to_mongo_uses_id_alias_and_drops_null_id():
    doc = _user().to_mongo()
    assert "_id" not in doc  # Mongo generates it
    assert "id" not in doc
    assert doc["role"] == "admin"  # plain string, ready for BSON
    assert isinstance(doc["created_at"], datetime)


def test_user_roundtrip_from_mongo_document():
    original = _user()
    stored = {"_id": ObjectId(), **original.to_mongo()}
    restored = UserDoc.model_validate(stored)
    assert restored.id == stored["_id"]
    assert isinstance(restored.to_mongo()["_id"], ObjectId)
    assert restored.to_api()["id"] == str(stored["_id"])


def test_user_rejects_unknown_fields_and_bad_role():
    with pytest.raises(ValidationError):
        _user(is_superuser=True)
    with pytest.raises(ValidationError):
        _user(role="superuser")


def test_user_rejects_malformed_email():
    with pytest.raises(ValidationError):
        _user(email="not-an-email")


# --------------------------------------------------------------------------- #
# patients
# --------------------------------------------------------------------------- #
def test_patient_dob_accepts_iso_string_and_stores_datetime():
    patient = _patient()
    assert isinstance(patient.date_of_birth, datetime)
    assert patient.date_of_birth.tzinfo is not None
    assert patient.to_mongo()["date_of_birth"] == datetime(1990, 5, 4, tzinfo=timezone.utc)


def test_patient_dob_serialises_to_iso_date_in_api_payload():
    patient = _patient()
    patient.id = ObjectId()
    api = patient.to_api()
    assert api["date_of_birth"] == "1990-05-04"
    assert isinstance(api["id"], str)
    assert api["id"] == str(patient.id)


def test_patient_rejects_future_date_of_birth():
    future = (utcnow() + timedelta(days=30)).date().isoformat()
    with pytest.raises(ValidationError, match="future"):
        _patient(date_of_birth=future)


def test_patient_rejects_invalid_sex_and_empty_name():
    with pytest.raises(ValidationError):
        _patient(sex="robot")
    with pytest.raises(ValidationError):
        _patient(full_name="")


# --------------------------------------------------------------------------- #
# screenings (discriminated union + status rules)
# --------------------------------------------------------------------------- #
def test_dr_screening_validates_and_maps_result_kind():
    screening = _dr_screening()
    assert screening.result.kind == "dr"
    assert screening.result.grade == 2


def test_ecg_screening_validates():
    screening = ScreeningDoc(
        type="ecg",
        patient_id=ObjectId(),
        created_by=ObjectId(),
        status="completed",
        result=ECGResult(
            counts={"N": 120, "S": 3, "V": 2, "F": 0, "Q": 1},
            total_beats=126,
            flagged_total=6,
            fs_hz=360.0,
        ),
    )
    assert screening.result.kind == "ecg"
    assert screening.result.total_beats == 126


def test_result_kind_must_match_screening_type():
    with pytest.raises(ValidationError, match="does not match"):
        _dr_screening(result=ECGResult(counts={"N": 1}, total_beats=1))


def test_completed_screening_requires_a_result():
    with pytest.raises(ValidationError, match="must carry a result"):
        _dr_screening(result=None)


def test_failed_screening_requires_an_error_message():
    with pytest.raises(ValidationError, match="error_message"):
        _dr_screening(status="failed", result=None)


def test_dr_grade_is_bounded():
    with pytest.raises(ValidationError):
        _dr_screening(result=DRResult(grade=5, confidence=0.5))
    with pytest.raises(ValidationError):
        _dr_screening(result=DRResult(grade=2, confidence=1.5))


def test_screening_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        _dr_screening(diagnosis="severe NPDR")


# --------------------------------------------------------------------------- #
# audit logs
# --------------------------------------------------------------------------- #
def test_audit_action_must_be_namespaced():
    log = AuditDoc(
        actor_id=ObjectId(),
        actor_email="admin@clinic.org",
        action="patient.create",
        resource_type="patient",
        resource_id="PAT-000123",
    )
    assert log.to_mongo()["action"] == "patient.create"

    with pytest.raises(ValidationError, match="pattern"):
        AuditDoc(
            actor_email="admin@clinic.org",
            action="PatientCreated",
            resource_type="patient",
        )


def test_audit_rejects_unknown_resource_type():
    with pytest.raises(ValidationError):
        AuditDoc(
            actor_email="admin@clinic.org",
            action="patient.create",
            resource_type="database",
        )
