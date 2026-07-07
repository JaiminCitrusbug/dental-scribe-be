"""Dashboard analytics orchestration.

Patient and session metrics are real. Report metrics are placeholders (0/[])
until the report slice adds those tables.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.clinic.models import Clinic
from src.domain.patient.services import PatientDomainServices
from src.domain.report.services import ReportDomainServices
from src.domain.scribe.services import ScribeDomainServices
from src.schemas.patient import PatientResponse


class DashboardAppServices:
    def __init__(self, session: AsyncSession) -> None:
        self.patients = PatientDomainServices(session)
        self.scribe = ScribeDomainServices(session)
        self.reports = ReportDomainServices(session)

    async def summary(self, clinic: Clinic) -> dict:
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        week_start = (now - timedelta(days=now.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )

        total_patients = await self.patients.count(clinic.id)
        new_this_month = await self.patients.count_since(clinic.id, month_start)
        sessions_this_week = await self.scribe.count_since(clinic.id, week_start)
        reports_generated = await self.reports.count_reports(clinic.id)
        avg_seconds = await self.scribe.avg_duration_seconds(clinic.id)
        avg_visit_minutes = round(avg_seconds / 60, 1) if avg_seconds else 0
        recent = await self.patients.recent(clinic.id, limit=5)
        recent_sessions, _ = await self.scribe.list_sessions(clinic.id, page=1, page_size=5)
        recent_report_rows, _ = await self.reports.list_reports(clinic.id, page=1, page_size=5)

        return {
            "total_patients": total_patients,
            "new_patients_this_month": new_this_month,
            "sessions_this_week": sessions_this_week,
            "reports_generated": reports_generated,
            "avg_visit_minutes": avg_visit_minutes,
            "recent_patients": [
                PatientResponse.model_validate(p).model_dump(mode="json") for p in recent
            ],
            "recent_sessions": [
                {
                    "id": str(s.id),
                    "patient_id": str(s.patient_id),
                    "procedure_type": s.procedure_type,
                    "status": s.status,
                    "created_at": s.created_at.isoformat(),
                }
                for s in recent_sessions
            ],
            "recent_reports": [
                {
                    "id": str(r.id),
                    "scribe_session_id": str(r.scribe_session_id),
                    "grounding_source": r.grounding_source,
                    "created_at": r.created_at.isoformat(),
                }
                for r in recent_report_rows
            ],
            "sessions_trend": [],
        }
