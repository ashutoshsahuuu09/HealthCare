"""Screening documents: diabetic retinopathy (dr) and ECG arrhythmia (ecg)."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.models.common import MongoBase, OID, StrictBase, utcnow

# AHA/AMI beat annotation codes used by MIT-BIH.
BEAT_LABELS: tuple[str, ...] = ("N", "S", "V", "F", "Q")


class ScreeningType(str, Enum):
    DR = "dr"
    ECG = "ecg"


class ScreeningStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class BeatLabel(str, Enum):
    N = "N"  # normal
    S = "S"  # supraventricular ectopic
    V = "V"  # ventricular ectopic
    F = "F"  # fusion
    Q = "Q"  # unknown / unclassifiable


# --------------------------------------------------------------------------- #
# results (discriminated union on `kind`)
# --------------------------------------------------------------------------- #
class DRResult(StrictBase):
    """Diabetic retinopathy grade 0-4 + Grad-CAM artefact references."""

    kind: Literal["dr"] = "dr"
    grade: int = Field(ge=0, le=4, description="0=none .. 4=proliferative DR")
    confidence: float = Field(ge=0, le=1)
    class_probs: list[float] | None = Field(
        default=None, description="softmax over the 5 grades, index == grade"
    )
    image_file_id: OID | None = None
    heatmap_file_id: OID | None = None
    model_version: str = Field(min_length=1, max_length=64, default="untrained-v0")
    inference_ms: int | None = Field(default=None, ge=0)


class BeatFlag(StrictBase):
    """A single beat selected for review on the ECG chart."""

    index: int = Field(ge=0, description="beat index within the recording")
    label: BeatLabel
    start_ms: float | None = Field(default=None, ge=0)
    rr_ms: float | None = Field(default=None, ge=0, description="RR interval before the beat")
    confidence: float | None = Field(default=None, ge=0, le=1)


class ECGResult(StrictBase):
    """Beat-level classification summary for one uploaded signal."""

    kind: Literal["ecg"] = "ecg"
    counts: dict[str, int] = Field(
        default_factory=dict, description="beat totals per label (N/S/V/F/Q)"
    )
    total_beats: int = Field(ge=0)
    flagged: list[BeatFlag] = Field(default_factory=list)
    flagged_total: int = Field(ge=0, default=0)
    signal_file_id: OID | None = Field(
        default=None, description="GridFS JSON: downsampled trace + every beat"
    )
    fs_hz: float | None = Field(default=None, gt=0, description="sampling frequency")
    model_version: str = Field(min_length=1, max_length=64, default="untrained-v0")
    inference_ms: int | None = Field(default=None, ge=0)


ScreeningResult = Annotated[DRResult | ECGResult, Field(discriminator="kind")]


# --------------------------------------------------------------------------- #
# screening document
# --------------------------------------------------------------------------- #
class ScreeningDoc(MongoBase):
    """Document for the `screenings` collection."""

    type: ScreeningType
    patient_id: OID
    status: ScreeningStatus = ScreeningStatus.PENDING
    result: ScreeningResult | None = None
    error_message: str | None = Field(default=None, max_length=500)
    report_file_id: OID | None = None
    created_by: OID
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    @model_validator(mode="after")
    def _consistency(self) -> "ScreeningDoc":
        if self.status == ScreeningStatus.COMPLETED and self.result is None:
            raise ValueError("a completed screening must carry a result")
        if self.status == ScreeningStatus.FAILED and not self.error_message:
            raise ValueError("a failed screening must carry an error_message")
        if self.result is not None and self.result.kind != self.type:
            raise ValueError(
                f"result kind {self.result.kind!r} does not match type {self.type!r}"
            )
        return self
