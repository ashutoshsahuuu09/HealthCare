"""Apply `$jsonSchema` collection validators.

The schema documents live in `mongo-init/validation/<collection>.json` (one per
collection) and are the single source of truth shared with the Mongo container.
They are applied at startup:

* first boot  -> `create` with the validator
* later boots -> `collMod` (validator evolves with the code)
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from pymongo.errors import OperationFailure

from app.core.config import settings

logger = logging.getLogger(__name__)

# Collections that carry a schema validator (GridFS buckets are excluded).
VALIDATED_COLLECTIONS: tuple[str, ...] = (
    "users",
    "patients",
    "screenings",
    "audit_logs",
)

_NAMESPACE_EXISTS = 48


def load_validators(directory: Path | None = None) -> dict[str, dict[str, Any]]:
    """Read the validator documents from disk."""
    directory = Path(directory) if directory else settings.resolved_validation_dir
    if not directory.is_dir():
        raise FileNotFoundError(
            f"validation schema directory not found: {directory} "
            "(set VALIDATION_SCHEMA_DIR or run from the repository layout)"
        )

    validators: dict[str, dict[str, Any]] = {}
    for name in VALIDATED_COLLECTIONS:
        path = directory / f"{name}.json"
        if not path.is_file():
            raise FileNotFoundError(f"missing schema validator: {path}")
        validators[name] = json.loads(path.read_text(encoding="utf-8"))
    return validators


async def apply_schema_validators(
    database,
    *,
    directory: Path | None = None,
    validation_level: str = "moderate",
    validation_action: str = "error",
) -> list[str]:
    """Create / update the schema validators. Returns applied collection names."""
    applied: list[str] = []
    for name, spec in load_validators(directory).items():
        validator = spec["validator"]
        level = spec.get("validationLevel", validation_level)
        action = spec.get("validationAction", validation_action)
        try:
            await database.command(
                {
                    "create": name,
                    "validator": validator,
                    "validationLevel": level,
                    "validationAction": action,
                }
            )
        except OperationFailure as exc:  # already exists -> refresh validator
            if exc.code != _NAMESPACE_EXISTS:
                raise
            await database.command(
                {
                    "collMod": name,
                    "validator": validator,
                    "validationLevel": level,
                    "validationAction": action,
                }
            )
        applied.append(name)
    logger.info("schema validators applied: %s", ", ".join(applied))
    return applied
