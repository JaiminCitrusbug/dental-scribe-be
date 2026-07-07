"""Report ORM models. Map to `summaries`, `reports`, `report_shares`."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.utils.custom_models import ActivityTracking


class Summary(ActivityTracking):
    __tablename__ = "summaries"

    scribe_session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(60), nullable=True)


class Report(ActivityTracking):
    __tablename__ = "reports"

    scribe_session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True
    )
    clinic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="final")
    grounding_source: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    max_similarity: Mapped[float | None] = mapped_column(Numeric(6, 5), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(60), nullable=True)
    disclaimer: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (Index("idx_reports_clinic_id", "clinic_id"),)


class ReportShare(ActivityTracking):
    __tablename__ = "report_shares"

    report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    clinic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    share_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    access_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_accessed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (Index("idx_report_shares_share_token", "share_token", unique=True),)
