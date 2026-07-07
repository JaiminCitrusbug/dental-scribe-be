"""Clinic ORM model (the auth entity). Maps to `clinics` in DATABASE_SCHEMA.dbml."""

from sqlalchemy import Boolean, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.utils.custom_models import ActivityTracking


class Clinic(ActivityTracking):
    __tablename__ = "clinics"

    clinic_name: Mapped[str] = mapped_column(String(150), nullable=False)
    contact_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        Index("idx_clinics_email", "email", unique=True),
    )
