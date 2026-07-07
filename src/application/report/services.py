"""Report business orchestration: generation, retrieval, share links, public view."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from config.env_config import settings
from src.application.report.generation import ReportGenerationService
from src.domain.clinic.models import Clinic
from src.domain.clinic.services import ClinicDomainServices
from src.domain.patient.services import PatientDomainServices
from src.domain.report.models import Report, Summary
from src.domain.report.services import ReportDomainServices
from src.domain.scribe.services import ScribeDomainServices


class ReportAppServices:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.reports = ReportDomainServices(session)
        self.scribe = ScribeDomainServices(session)
        self.patients = PatientDomainServices(session)
        self.clinics = ClinicDomainServices(session)

    async def generate(
        self, clinic: Clinic, session_id: uuid.UUID
    ) -> tuple[Report, Summary]:
        return await ReportGenerationService(self.session).generate(clinic, session_id)

    async def regenerate_summary(self, clinic: Clinic, session_id: uuid.UUID) -> Summary:
        return await ReportGenerationService(self.session).regenerate_summary(clinic, session_id)

    async def regenerate_report(
        self, clinic: Clinic, session_id: uuid.UUID
    ) -> tuple[Report, Summary]:
        return await ReportGenerationService(self.session).regenerate_report(clinic, session_id)

    async def get_for_session(
        self, clinic: Clinic, session_id: uuid.UUID
    ) -> tuple[Report, Summary | None]:
        report = await self.reports.get_report_by_session(clinic.id, session_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Report not found")
        summary = await self.reports.get_summary(session_id)
        return report, summary

    async def enrich(self, clinic_id: uuid.UUID, report: Report) -> dict:
        session = await self.scribe.get_session(clinic_id, report.scribe_session_id)
        patient_name = None
        procedure = None
        if session is not None:
            procedure = session.procedure_type
            patient = await self.patients.get_by_id(clinic_id, session.patient_id)
            if patient is not None:
                patient_name = f"{patient.first_name} {patient.last_name}"
        return {"patient_name": patient_name, "procedure_type": procedure}

    async def create_share(self, clinic: Clinic, report_id: uuid.UUID) -> dict:
        report = await self.reports.get_report(clinic.id, report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Report not found")
        token = secrets.token_urlsafe(32)[:64]
        expires_at = datetime.now(timezone.utc) + timedelta(days=settings.share_token_expiry_days)
        await self.reports.create_share(report.id, clinic.id, token, expires_at)
        return {
            "token": token,
            "url": f"{settings.frontend_url}/shared/{token}",
            "expires_at": expires_at,
        }

    async def public_view(self, token: str) -> dict:
        share = await self.reports.get_active_share(token)
        if share is None or share.expires_at < datetime.now(timezone.utc):
            raise HTTPException(
                status_code=404, detail="This shared report link is invalid or has expired."
            )
        report = await self.reports.get_report_unscoped(share.report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Report not found")
        await self.reports.touch_share(share)

        session = await self.scribe.get_session(share.clinic_id, report.scribe_session_id)
        clinic = await self.clinics.get_by_id(share.clinic_id)
        summary = await self.reports.get_summary(report.scribe_session_id)
        patient_first = None
        procedure = None
        if session is not None:
            procedure = session.procedure_type
            patient = await self.patients.get_by_id(share.clinic_id, session.patient_id)
            if patient is not None:
                patient_first = patient.first_name

        return {
            "clinic_name": clinic.clinic_name if clinic else None,
            "patient_first_name": patient_first,
            "procedure_type": procedure,
            "grounding_source": report.grounding_source,
            "summary": summary.content if summary else None,
            "content": report.content,
            "disclaimer": report.disclaimer,
            "generated_at": report.created_at.isoformat(),
        }
