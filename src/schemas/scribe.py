"""Scribe request/response contracts."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.schemas.patient import PatientCreate


class ScribeSessionStart(BaseModel):
    """Start a session against an existing patient OR a new one (exactly one).

    No procedure is chosen up front - the treatment/diagnosis is inferred from the
    conversation during report generation.
    """

    patient_id: uuid.UUID | None = None
    new_patient: PatientCreate | None = None
    title: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _exactly_one_patient(self) -> "ScribeSessionStart":
        if bool(self.patient_id) == bool(self.new_patient):
            raise ValueError("Provide exactly one of patient_id or new_patient")
        return self


class TranscriptSegmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sequence_index: int
    speaker_label: str | None
    content: str
    start_time: float | None
    end_time: float | None


class ScribeSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    procedure_type: str | None
    title: str | None
    status: str
    transcript_text: str | None
    duration_seconds: int | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
