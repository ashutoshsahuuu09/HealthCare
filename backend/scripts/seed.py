"""Seed script: demo accounts + sample patients (idempotent).

Run from the `backend` directory:

    python -m scripts.seed

Creates (only if they do not exist yet):

* one `admin` account
* one `health_worker` account
* a handful of clearly-synthetic patient records owned by the admin

Everything is driven by environment variables - no secret is hard coded in
the repository. The script is safe to re-run: existing records are left
untouched.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

# Allow `python scripts/seed.py` as well as `python -m scripts.seed`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.indexes import create_indexes  # noqa: E402
from app.db.mongo import close_db, connect_db, get_db  # noqa: E402
from app.db.validation import apply_schema_validators  # noqa: E402
from app.models.patient import PatientDoc, Sex  # noqa: E402
from app.models.user import UserDoc, UserRole  # noqa: E402

# Dev-only defaults; override via the environment (see .env.example).
# `example.com` is IANA-reserved for documentation - email-validator rejects
# `.local`/`.test` special-use domains, and no real mailbox can receive mail.
ADMIN_EMAIL = os.environ.get("SEED_ADMIN_EMAIL", "admin@screening.example.com")
ADMIN_PASSWORD = os.environ.get("SEED_ADMIN_PASSWORD", "Admin@12345")
WORKER_EMAIL = os.environ.get("SEED_WORKER_EMAIL", "worker@screening.example.com")
WORKER_PASSWORD = os.environ.get("SEED_WORKER_PASSWORD", "Worker@12345")

# Synthetic demo identities - these are NOT real patients.
SAMPLE_PATIENTS: tuple[dict, ...] = (
    {
        "patient_id": "PAT-DEMO001",
        "full_name": "Asha Demo",
        "date_of_birth": "1988-04-12",
        "sex": Sex.FEMALE,
        "phone": "+91 98765 43210",
        "notes": "Synthetic demo record created by scripts/seed.py",
    },
    {
        "patient_id": "PAT-DEMO002",
        "full_name": "Ravi Sample",
        "date_of_birth": "1975-11-02",
        "sex": Sex.MALE,
        "phone": "+91 91234 56789",
        "notes": "Synthetic demo record created by scripts/seed.py",
    },
    {
        "patient_id": "PAT-DEMO003",
        "full_name": "Meera Testcase",
        "date_of_birth": "1996-07-25",
        "sex": Sex.OTHER,
        "phone": None,
        "notes": "Synthetic demo record created by scripts/seed.py",
    },
)


async def _ensure_user(database, *, email: str, password: str, role: UserRole, full_name: str) -> str:
    """Insert the account if missing. Returns 'created' or 'exists'."""
    existing = await database.users.find_one({"email": email})
    if existing is not None:
        return "exists"
    document = UserDoc(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
    )
    await database.users.insert_one(document.to_mongo())
    return "created"


async def _ensure_patient(database, *, owner_id, spec: dict) -> str:
    """Insert the patient if its code is free. Returns 'created' or 'exists'."""
    existing = await database.patients.find_one({"patient_id": spec["patient_id"]})
    if existing is not None:
        return "exists"
    document = PatientDoc(
        patient_id=spec["patient_id"],
        full_name=spec["full_name"],
        date_of_birth=spec["date_of_birth"],
        sex=spec["sex"],
        phone=spec["phone"],
        notes=spec["notes"],
        created_by=owner_id,
    )
    await database.patients.insert_one(document.to_mongo())
    return "created"


async def seed() -> None:
    await connect_db()
    database = get_db()

    # The seed script doubles as a one-command bootstrap for a fresh database.
    await apply_schema_validators(database)
    await create_indexes(database)

    results: list[tuple[str, str]] = []
    results.append(
        (
            f"admin account {ADMIN_EMAIL}",
            await _ensure_user(
                database,
                email=ADMIN_EMAIL,
                password=ADMIN_PASSWORD,
                role=UserRole.ADMIN,
                full_name="Clinic Administrator",
            ),
        )
    )
    results.append(
        (
            f"health worker account {WORKER_EMAIL}",
            await _ensure_user(
                database,
                email=WORKER_EMAIL,
                password=WORKER_PASSWORD,
                role=UserRole.HEALTH_WORKER,
                full_name="Demo Health Worker",
            ),
        )
    )

    admin = await database.users.find_one({"email": ADMIN_EMAIL})
    if admin is None:  # pragma: no cover - defensive
        raise RuntimeError("admin account could not be created")
    for spec in SAMPLE_PATIENTS:
        results.append(
            (
                f"patient {spec['patient_id']} ({spec['full_name']})",
                await _ensure_patient(database, owner_id=admin["_id"], spec=spec),
            )
        )

    print(f"Database: {settings.mongo_db_name}")
    print(f"URI:      {settings.mongo_uri.rsplit('@', 1)[-1]}")
    print()
    for label, outcome in results:
        print(f"  [{'x' if outcome == 'created' else ' '} ] {label}: {outcome}")
    print()
    print("Login credentials (change them before any real deployment):")
    print(f"  admin         {ADMIN_EMAIL} / {ADMIN_PASSWORD}")
    print(f"  health worker {WORKER_EMAIL} / {WORKER_PASSWORD}")

    await close_db()


def main() -> int:
    try:
        asyncio.run(seed())
    except Exception as exc:  # noqa: BLE001 - surface a clean error to the CLI
        print(f"seed failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
