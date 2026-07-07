"""Patient ORM model. Maps to `patients` in DATABASE_SCHEMA.dbml."""

import uuid
from datetime import date

from sqlalchemy import Date, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.utils.custom_models import ActivityTracking


class Patient(ActivityTracking):
    __tablename__ = "patients"

    # Loosely coupled to clinics.id (validated at the application layer; no DB FK).
    clinic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    first_name: Mapped[str] = mapped_column(String(80), nullable=False)
    last_name: Mapped[str] = mapped_column(String(80), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    medical_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("idx_patients_clinic_id", "clinic_id"),
        Index("idx_patients_clinic_id_created_at", "clinic_id", "created_at"),
        Index("idx_patients_clinic_id_name", "clinic_id", "last_name", "first_name"),
    )
