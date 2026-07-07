"""Patient domain services - database operations only, scoped to a clinic."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.patient.models import Patient
from src.utils.dates import day_end_exclusive, day_start


class PatientDomainServices:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, clinic_id: uuid.UUID, **fields) -> Patient:
        patient = Patient(clinic_id=clinic_id, **fields)
        self.session.add(patient)
        await self.session.flush()
        await self.session.refresh(patient)
        return patient

    async def get_by_id(
        self, clinic_id: uuid.UUID, patient_id: uuid.UUID
    ) -> Patient | None:
        result = await self.session.execute(
            select(Patient).where(
                Patient.id == patient_id,
                Patient.clinic_id == clinic_id,
                Patient.is_active.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def list(
        self,
        clinic_id: uuid.UUID,
        *,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
        sort_by: str = "created_at",
        order: str = "desc",
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> tuple[list[Patient], int]:
        conditions = [Patient.clinic_id == clinic_id, Patient.is_active.is_(True)]
        df = day_start(date_from)
        dt = day_end_exclusive(date_to)
        if df is not None:
            conditions.append(Patient.created_at >= df)
        if dt is not None:
            conditions.append(Patient.created_at < dt)
        if search:
            like = f"%{search.strip()}%"
            conditions.append(
                or_(
                    Patient.first_name.ilike(like),
                    Patient.last_name.ilike(like),
                    Patient.email.ilike(like),
                )
            )

        direction = asc if order == "asc" else desc
        sort_columns = {
            "name": [Patient.last_name, Patient.first_name],
            "dob": [Patient.date_of_birth],
            "created_at": [Patient.created_at],
        }.get(sort_by, [Patient.created_at])

        total = await self.session.scalar(
            select(func.count()).select_from(Patient).where(*conditions)
        )
        result = await self.session.execute(
            select(Patient)
            .where(*conditions)
            .order_by(*[direction(c) for c in sort_columns])
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), int(total or 0)

    async def update(self, patient: Patient, **fields) -> Patient:
        for key, value in fields.items():
            setattr(patient, key, value)
        await self.session.flush()
        await self.session.refresh(patient)
        return patient

    async def soft_delete(self, patient: Patient) -> None:
        patient.is_active = False
        await self.session.flush()

    async def count(self, clinic_id: uuid.UUID) -> int:
        total = await self.session.scalar(
            select(func.count())
            .select_from(Patient)
            .where(Patient.clinic_id == clinic_id, Patient.is_active.is_(True))
        )
        return int(total or 0)

    async def count_since(self, clinic_id: uuid.UUID, since: datetime) -> int:
        total = await self.session.scalar(
            select(func.count())
            .select_from(Patient)
            .where(
                Patient.clinic_id == clinic_id,
                Patient.is_active.is_(True),
                Patient.created_at >= since,
            )
        )
        return int(total or 0)

    async def recent(self, clinic_id: uuid.UUID, limit: int = 5) -> list[Patient]:
        result = await self.session.execute(
            select(Patient)
            .where(Patient.clinic_id == clinic_id, Patient.is_active.is_(True))
            .order_by(Patient.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
