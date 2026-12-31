"""Index definitions - created idempotently on startup and in tests.

Highlights
---------
* `users.email`          -> UNIQUE (login identity)
* `patients.patient_id`  -> UNIQUE (human readable record code)
* `screenings`           -> compound indexes for history + dashboard queries
* `audit_logs`           -> time-ordered lookups by actor / resource
* `patients`             -> text index for name / code search
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

IndexSpec = tuple[list[tuple[str, int | str]], dict[str, Any]]

INDEXES: dict[str, list[IndexSpec]] = {
    "users": [
        ([("email", 1)], {"unique": True, "name": "uniq_users_email"}),
        ([("role", 1)], {"name": "idx_users_role"}),
        ([("created_at", -1)], {"name": "idx_users_created_at"}),
    ],
    "patients": [
        ([("patient_id", 1)], {"unique": True, "name": "uniq_patients_patient_id"}),
        ([("created_by", 1), ("created_at", -1)], {"name": "idx_patients_owner_created"}),
        ([("full_name", 1)], {"name": "idx_patients_full_name"}),
        ([("date_of_birth", -1)], {"name": "idx_patients_dob"}),
        (
            [("full_name", "text"), ("patient_id", "text")],
            {
                "name": "txt_patients_search",
                "weights": {"full_name": 10, "patient_id": 5},
            },
        ),
    ],
    "screenings": [
        ([("patient_id", 1), ("created_at", -1)], {"name": "idx_screenings_patient_created"}),
        ([("created_by", 1), ("created_at", -1)], {"name": "idx_screenings_owner_created"}),
        ([("type", 1), ("created_at", -1)], {"name": "idx_screenings_type_created"}),
        ([("status", 1)], {"name": "idx_screenings_status"}),
        ([("created_at", -1)], {"name": "idx_screenings_created_at"}),
    ],
    "audit_logs": [
        ([("actor_id", 1), ("ts", -1)], {"name": "idx_audit_actor_ts"}),
        ([("resource_type", 1), ("resource_id", 1)], {"name": "idx_audit_resource"}),
        ([("ts", -1)], {"name": "idx_audit_ts"}),
        ([("action", 1)], {"name": "idx_audit_action"}),
    ],
}


async def create_indexes(database) -> list[str]:
    """Create every index above. Safe to call repeatedly. Returns index names."""
    created: list[str] = []
    for collection_name, specs in INDEXES.items():
        collection = database[collection_name]
        for keys, options in specs:
            name = await collection.create_index(keys, **options)
            created.append(f"{collection_name}.{name}")
    logger.info("created %d indexes", len(created))
    return created


async def index_names(database, collection_name: str) -> dict[str, Any]:
    """Introspection helper used by the test-suite."""
    return await database[collection_name].index_information()
