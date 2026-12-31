"""Shared Pydantic building blocks.

`OID` is a transparent ObjectId type:

* validation accepts ObjectId / 24-char hex string
* python-mode dump keeps a real `ObjectId` (what MongoDB insert needs)
* json-mode dump produces a hex `str` (what the API returns)
* the generated OpenAPI schema describes it as a 24-hex string
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any

from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field, GetPydanticSchema
from pydantic_core import core_schema


def utcnow() -> datetime:
    """Timezone-aware UTC now (Mongo stores UTC millis)."""
    return datetime.now(timezone.utc)


def _coerce_object_id(value: Any) -> ObjectId:
    if isinstance(value, ObjectId):
        return value
    if isinstance(value, str) and ObjectId.is_valid(value):
        return ObjectId(value)
    raise ValueError(f"not a valid ObjectId: {value!r}")


def _object_id_schema(source_type: Any, handler: Any) -> core_schema.CoreSchema:
    return core_schema.no_info_plain_validator_function(
        _coerce_object_id,
        json_schema_input_schema=core_schema.str_schema(
            pattern=r"^[0-9a-fA-F]{24}$"
        ),
        serialization=core_schema.plain_serializer_function_ser_schema(
            str,
            return_schema=core_schema.str_schema(),
            when_used="json",
        ),
    )


OID = Annotated[ObjectId, GetPydanticSchema(_object_id_schema)]


class StrictBase(BaseModel):
    """Base for embedded documents: unknown fields are rejected."""

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=True,
    )


class MongoBase(StrictBase):
    """Base for top-level collection documents (`_id` mapped to `id`)."""

    id: OID | None = Field(default=None, alias="_id")

    def to_mongo(self) -> dict[str, Any]:
        """Document ready for `insert_one` / `replace_one` (no null `_id`)."""
        data = self.model_dump(by_alias=True)
        if data.get("_id") is None:
            data.pop("_id", None)
        return data

    def to_api(self) -> dict[str, Any]:
        """JSON-safe payload for API responses (`id` instead of `_id`)."""
        return self.model_dump(mode="json", by_alias=False)
