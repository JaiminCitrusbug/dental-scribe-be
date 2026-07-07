"""Patient business orchestration (ownership scoped to the current clinic)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from src.domain.clinic.models import Clinic
from src.domain.patient.models import Patient
from src.domain.patient.services import PatientDomainServices
from src.schemas.patient import PatientCreate, PatientUpdate
from src.utils.response_messages import Messages


class PatientAppServices:
    def __init__(self, session: AsyncSession) -> None:
        self.patients = PatientDomainServices(session)

    async def create(self, clinic: Clinic, data: PatientCreate) -> Patient:
        return await self.patients.create(clinic.id, **data.model_dump())

    async def get(self, clinic: Clinic, patient_id: uuid.UUID) -> Patient:
        patient = await self.patients.get_by_id(clinic.id, patient_id)
        if patient is None:
            raise HTTPException(status_code=404, detail=Messages.NOT_FOUND)
        return patient

    async def list(
        self,
        clinic: Clinic,
        search: str | None,
        page: int,
        page_size: int,
        sort_by: str = "created_at",
        order: str = "desc",
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> tuple[list[Patient], int]:
        return await self.patients.list(
            clinic.id,
            search=search,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            order=order,
            date_from=date_from,
            date_to=date_to,
        )

    async def update(
        self, clinic: Clinic, patient_id: uuid.UUID, data: PatientUpdate
    ) -> Patient:
        patient = await self.get(clinic, patient_id)
        return await self.patients.update(patient, **data.model_dump(exclude_unset=True))

    async def delete(self, clinic: Clinic, patient_id: uuid.UUID) -> None:
        patient = await self.get(clinic, patient_id)
        await self.patients.soft_delete(patient)
