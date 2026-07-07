"""Scribe business orchestration: patient select/create + session lifecycle."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from src.domain.clinic.models import Clinic
from src.domain.patient.services import PatientDomainServices
from src.domain.scribe.models import ScribeSession
from src.domain.scribe.services import ScribeDomainServices
from src.schemas.scribe import ScribeSessionStart
from src.utils.response_messages import Messages


class ScribeAppServices:
    def __init__(self, session: AsyncSession) -> None:
        self.scribe = ScribeDomainServices(session)
        self.patients = PatientDomainServices(session)

    async def start_session(self, clinic: Clinic, data: ScribeSessionStart) -> ScribeSession:
        if data.new_patient is not None:
            patient = await self.patients.create(clinic.id, **data.new_patient.model_dump())
        else:
            assert data.patient_id is not None
            patient = await self.patients.get_by_id(clinic.id, data.patient_id)
            if patient is None:
                raise HTTPException(status_code=404, detail="Patient not found")

        # No procedure up front - it is inferred from the transcript at report time.
        return await self.scribe.create_session(clinic.id, patient.id, None, data.title)

    async def get_session(self, clinic: Clinic, session_id: uuid.UUID) -> ScribeSession:
        session = await self.scribe.get_session(clinic.id, session_id)
        if session is None:
            raise HTTPException(status_code=404, detail=Messages.NOT_FOUND)
        return session

    async def list_sessions(
        self,
        clinic: Clinic,
        page: int,
        page_size: int,
        patient_id: uuid.UUID | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        order: str = "desc",
        status: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> tuple[list[ScribeSession], int]:
        return await self.scribe.list_sessions(
            clinic.id,
            page,
            page_size,
            patient_id,
            search,
            sort_by,
            order,
            status,
            date_from,
            date_to,
        )

    async def patient_name(self, clinic: Clinic, patient_id: uuid.UUID) -> str | None:
        patient = await self.patients.get_by_id(clinic.id, patient_id)
        return f"{patient.first_name} {patient.last_name}" if patient else None

    async def finish_session(self, clinic: Clinic, session_id: uuid.UUID) -> ScribeSession:
        session = await self.get_session(clinic, session_id)
        segments = await self.scribe.get_segments(session_id)
        transcript_text = "\n".join(
            f"{(s.speaker_label or 'speaker')}: {s.content}" for s in segments
        )
        await self.scribe.save_transcript(session, transcript_text, completed=True)
        return session

    async def delete_session(self, clinic: Clinic, session_id: uuid.UUID) -> None:
        session = await self.get_session(clinic, session_id)
        await self.scribe.soft_delete(session)
