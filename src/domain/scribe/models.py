"""Scribe ORM models. Map to `scribe_sessions` and `transcript_segments`.

Note: for the POC the procedure is stored as a slug string on the session
(`procedure_type`) rather than via the procedure_types lookup table - this keeps
KB retrieval (filter by procedure slug) simple. Documented deviation from
DATABASE_SCHEMA.dbml.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.utils.custom_models import ActivityTracking


class ScribeSession(ActivityTracking):
    __tablename__ = "scribe_sessions"

    clinic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    procedure_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="recording")
    audio_storage_key: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # Ordered list of storage keys, one per recording sitting (pause/continue parts).
    audio_keys: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    transcript_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("idx_scribe_sessions_clinic_id", "clinic_id"),
        Index("idx_scribe_sessions_patient_id", "patient_id"),
        Index("idx_scribe_sessions_clinic_id_created_at", "clinic_id", "created_at"),
    )


class TranscriptSegment(ActivityTracking):
    __tablename__ = "transcript_segments"

    scribe_session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker_label: Mapped[str | None] = mapped_column(String(20), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    start_time: Mapped[float | None] = mapped_column(Numeric(9, 3), nullable=True)
    end_time: Mapped[float | None] = mapped_column(Numeric(9, 3), nullable=True)
    word_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sentiment_label: Mapped[str | None] = mapped_column(String(12), nullable=True)
    sentiment_score: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)

    __table_args__ = (
        Index("idx_transcript_segments_scribe_session_id", "scribe_session_id"),
        Index(
            "idx_transcript_segments_session_sequence",
            "scribe_session_id",
            "sequence_index",
            unique=True,
        ),
    )
