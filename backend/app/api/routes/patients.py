"""Patient records: create, search, view, update, soft delete, history.

Access model
------------
* `admin`         -> every record
* `health_worker` -> only records they created

Cross-owner access returns **404 rather than 403**: a 403 would confirm that
the record exists, letting anyone enumerate other patients' codes.
"""
from __future__ import annotations

import logging
import secrets

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pymongo.errors import DuplicateKeyError

from app.api.schemas import PatientCreate, PatientOut, PatientUpdate, ScreeningSummary
from app.core.deps import require_any_user
from app.db.mongo import get_database
from app.models.audit import ResourceType
from app.models.common import utcnow
from app.models.patient import PatientDoc, Sex
from app.models.screening import ScreeningDoc
from app.models.user import UserDoc, UserRole
from app.services.audit import audit_from_request
from app.utils.pagination import Page, PageParams

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/patients", tags=["patients"])

NOT_FOUND = "Patient not found"

# Unambiguous alphabet (no 0/O, 1/I/L) - these codes get read aloud.
_ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_ID_LENGTH = 8
_MAX_ID_ATTEMPTS = 5


def generate_patient_id() -> str:
    """`PAT-XXXXXXXX`, e.g. `PAT-K4M2XQ7B`."""
    body = "".join(secrets.choice(_ID_ALPHABET) for _ in range(_ID_LENGTH))
    return f"PAT-{body}"


async def _resolve_patient(database, user: UserDoc, code: str) -> PatientDoc:
    """Load a patient by its human code, enforcing the access model."""
    raw = await database.patients.find_one({"patient_id": code})
    if raw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    document = PatientDoc.model_validate(raw)
    if user.role != UserRole.ADMIN and document.created_by != user.id:
        # Hidden from non-owners: indistinguishable from a missing record.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    return document


def _scope_to_owner(query: dict, user: UserDoc) -> None:
    if user.role != UserRole.ADMIN:
        query["created_by"] = user.id


@router.post("", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
async def create_patient(
    payload: PatientCreate,
    request: Request,
    user: UserDoc = Depends(require_any_user),
    database=Depends(get_database),
) -> PatientOut:
    """Create a patient record; the code is auto-generated unless supplied."""
    auto_id = not payload.patient_id
    candidate = payload.patient_id or generate_patient_id()

    for _ in range(_MAX_ID_ATTEMPTS):
        document = PatientDoc(
            patient_id=candidate,
            full_name=payload.full_name,
            date_of_birth=payload.date_of_birth,
            sex=payload.sex,
            phone=payload.phone,
            notes=payload.notes,
            created_by=user.id,
        )
        try:
            result = await database.patients.insert_one(document.to_mongo())
        except DuplicateKeyError as exc:
            if not auto_id:
                # The client asked for a specific code that is already taken.
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Patient code {candidate!r} already exists",
                ) from exc
            candidate = generate_patient_id()  # astronomically unlikely: retry
            continue
        document.id = result.inserted_id  # back-fill the generated _id
        # Re-read: Mongo stores millisecond precision, so the in-memory
        # document's microsecond timestamps would not round-trip.
        stored = await database.patients.find_one({"_id": document.id})
        document = PatientDoc.model_validate(stored)
        break
    else:  # pragma: no cover - collision storm protection
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not allocate a unique patient code, please retry",
        )

    await audit_from_request(
        request,
        database,
        actor_id=user.id,
        actor_email=user.email,
        action="patient.create",
        resource_type=ResourceType.PATIENT,
        resource_id=document.patient_id,
        detail={"full_name": document.full_name},
    )
    return PatientOut.model_validate(document.to_api())


@router.get("", response_model=Page[PatientOut], summary="List / search patients")
async def list_patients(
    user: UserDoc = Depends(require_any_user),
    database=Depends(get_database),
    params: PageParams = Depends(),
    q: str | None = Query(default=None, max_length=100, description="name or code search"),
    sex: Sex | None = Query(default=None),
    is_active: bool | None = Query(default=None),
) -> Page[PatientOut]:
    """Newest-first page of records the caller is allowed to see."""
    query: dict = {}
    _scope_to_owner(query, user)
    if q and q.strip():
        # Uses the `txt_patients_search` text index (name weighted 10x over code).
        query["$text"] = {"$search": q.strip()}
    if sex is not None:
        query["sex"] = sex.value
    if is_active is not None:
        query["is_active"] = is_active

    total = await database.patients.count_documents(query)
    cursor = (
        database.patients.find(query)
        .sort("created_at", -1)
        .skip(params.skip)
        .limit(params.size)
    )
    raw = await cursor.to_list(length=params.size)
    items = [PatientOut.model_validate(PatientDoc.model_validate(doc).to_api()) for doc in raw]
    return Page.build(items, total, params)


@router.get("/{patient_code}", response_model=PatientOut, summary="Patient detail")
async def get_patient(
    patient_code: str,
    user: UserDoc = Depends(require_any_user),
    database=Depends(get_database),
) -> PatientOut:
    document = await _resolve_patient(database, user, patient_code)
    return PatientOut.model_validate(document.to_api())


@router.patch("/{patient_code}", response_model=PatientOut, summary="Update a patient")
async def update_patient(
    patient_code: str,
    payload: PatientUpdate,
    request: Request,
    user: UserDoc = Depends(require_any_user),
    database=Depends(get_database),
) -> PatientOut:
    """Partial update of the demographics the caller is allowed to edit."""
    document = await _resolve_patient(database, user, patient_code)

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            # 422: starlette deprecated its HTTP_422_* alias
            status_code=422,
            detail="No fields to update",
        )
    # `model_dump` keeps enum members; Mongo wants their plain values.
    if isinstance(changes.get("sex"), Sex):
        changes["sex"] = changes["sex"].value

    update: dict = {"updated_at": utcnow()}
    update.update(changes)

    await database.patients.update_one(
        {"_id": document.id}, {"$set": update}
    )
    await audit_from_request(
        request,
        database,
        actor_id=user.id,
        actor_email=user.email,
        action="patient.update",
        resource_type=ResourceType.PATIENT,
        resource_id=document.patient_id,
        detail={"fields": sorted(changes)},
    )

    refreshed = await database.patients.find_one({"_id": document.id})
    return PatientOut.model_validate(PatientDoc.model_validate(refreshed).to_api())


@router.delete("/{patient_code}", response_model=PatientOut, summary="Deactivate a patient")
async def delete_patient(
    patient_code: str,
    request: Request,
    user: UserDoc = Depends(require_any_user),
    database=Depends(get_database),
) -> PatientOut:
    """Soft delete: the record is flagged inactive, never physically removed."""
    document = await _resolve_patient(database, user, patient_code)

    if document.is_active:
        await database.patients.update_one(
            {"_id": document.id},
            {"$set": {"is_active": False, "updated_at": utcnow()}},
        )
        await audit_from_request(
            request,
            database,
            actor_id=user.id,
            actor_email=user.email,
            action="patient.delete",
            resource_type=ResourceType.PATIENT,
            resource_id=document.patient_id,
            detail={"full_name": document.full_name},
        )

    refreshed = await database.patients.find_one({"_id": document.id})
    return PatientOut.model_validate(PatientDoc.model_validate(refreshed).to_api())


@router.get(
    "/{patient_code}/screenings",
    response_model=Page[ScreeningSummary],
    summary="Screening history for a patient",
)
async def patient_screenings(
    patient_code: str,
    user: UserDoc = Depends(require_any_user),
    database=Depends(get_database),
    params: PageParams = Depends(),
) -> Page[ScreeningSummary]:
    """Newest-first screening history (populated from phase 5 onwards)."""
    document = await _resolve_patient(database, user, patient_code)

    query = {"patient_id": document.id}
    total = await database.screenings.count_documents(query)
    cursor = (
        database.screenings.find(query)
        .sort("created_at", -1)
        .skip(params.skip)
        .limit(params.size)
    )
    raw = await cursor.to_list(length=params.size)
    items = [
        ScreeningSummary.model_validate(ScreeningDoc.model_validate(doc).to_api())
        for doc in raw
    ]
    return Page.build(items, total, params)
