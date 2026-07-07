"""Report domain services - summaries, reports, and share links."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.patient.models import Patient
from src.domain.report.models import Report, ReportShare, Summary
from src.domain.scribe.models import ScribeSession
from src.utils.dates import day_end_exclusive, day_start


class ReportDomainServices:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ---- Summary ----
    async def upsert_summary(
        self, scribe_session_id: uuid.UUID, content: str, model_name: str | None
    ) -> Summary:
        existing = (
            await self.session.execute(
                select(Summary).where(Summary.scribe_session_id == scribe_session_id)
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.content = content
            existing.model_name = model_name
            await self.session.flush()
            return existing
        summary = Summary(scribe_session_id=scribe_session_id, content=content, model_name=model_name)
        self.session.add(summary)
        await self.session.flush()
        return summary

    async def get_summary(self, scribe_session_id: uuid.UUID) -> Summary | None:
        return (
            await self.session.execute(
                select(Summary).where(Summary.scribe_session_id == scribe_session_id)
            )
        ).scalar_one_or_none()

    # ---- Report ----
    async def upsert_report(
        self,
        *,
        scribe_session_id: uuid.UUID,
        clinic_id: uuid.UUID,
        grounding_source: str,
        content: dict | None,
        max_similarity: float | None,
        model_name: str | None,
        disclaimer: str | None,
        status: str = "final",
    ) -> Report:
        existing = (
            await self.session.execute(
                select(Report).where(Report.scribe_session_id == scribe_session_id)
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.grounding_source = grounding_source
            existing.content = content
            existing.max_similarity = max_similarity
            existing.model_name = model_name
            existing.disclaimer = disclaimer
            existing.status = status
            await self.session.flush()
            return existing
        report = Report(
            scribe_session_id=scribe_session_id,
            clinic_id=clinic_id,
            grounding_source=grounding_source,
            content=content,
            max_similarity=max_similarity,
            model_name=model_name,
            disclaimer=disclaimer,
            status=status,
        )
        self.session.add(report)
        await self.session.flush()
        return report

    async def get_report_by_session(
        self, clinic_id: uuid.UUID, scribe_session_id: uuid.UUID
    ) -> Report | None:
        return (
            await self.session.execute(
                select(Report).where(
                    Report.scribe_session_id == scribe_session_id,
                    Report.clinic_id == clinic_id,
                    Report.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()

    async def get_report(self, clinic_id: uuid.UUID, report_id: uuid.UUID) -> Report | None:
        return (
            await self.session.execute(
                select(Report).where(
                    Report.id == report_id,
                    Report.clinic_id == clinic_id,
                    Report.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()

    async def get_report_unscoped(self, report_id: uuid.UUID) -> Report | None:
        return (
            await self.session.execute(
                select(Report).where(Report.id == report_id, Report.is_active.is_(True))
            )
        ).scalar_one_or_none()

    async def list_reports(
        self,
        clinic_id: uuid.UUID,
        page: int = 1,
        page_size: int = 10,
        search: str | None = None,
        sort_by: str = "created_at",
        order: str = "desc",
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> tuple[list[Report], int]:
        conditions = [Report.clinic_id == clinic_id, Report.is_active.is_(True)]
        df = day_start(date_from)
        dt = day_end_exclusive(date_to)
        if df is not None:
            conditions.append(Report.created_at >= df)
        if dt is not None:
            conditions.append(Report.created_at < dt)
        needs_join = bool(search) or sort_by in ("patient", "procedure")
        if search:
            like = f"%{search.strip()}%"
            conditions.append(
                or_(
                    Patient.first_name.ilike(like),
                    Patient.last_name.ilike(like),
                    ScribeSession.procedure_type.ilike(like),
                )
            )

        direction = asc if order == "asc" else desc
        sort_columns = {
            "created_at": [Report.created_at],
            "grounding": [Report.grounding_source],
            "patient": [Patient.last_name, Patient.first_name],
            "procedure": [ScribeSession.procedure_type],
        }.get(sort_by, [Report.created_at])

        count_stmt = select(func.count()).select_from(Report)
        list_stmt = select(Report)
        if needs_join:
            join = lambda s: s.join(
                ScribeSession, ScribeSession.id == Report.scribe_session_id
            ).join(Patient, Patient.id == ScribeSession.patient_id)
            count_stmt = join(count_stmt)
            list_stmt = join(list_stmt)

        total = await self.session.scalar(count_stmt.where(*conditions))
        result = await self.session.execute(
            list_stmt.where(*conditions)
            .order_by(*[direction(c) for c in sort_columns])
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), int(total or 0)

    async def count_reports(self, clinic_id: uuid.UUID) -> int:
        total = await self.session.scalar(
            select(func.count())
            .select_from(Report)
            .where(Report.clinic_id == clinic_id, Report.is_active.is_(True))
        )
        return int(total or 0)

    # ---- Share ----
    async def create_share(
        self,
        report_id: uuid.UUID,
        clinic_id: uuid.UUID,
        share_token: str,
        expires_at: datetime,
    ) -> ReportShare:
        share = ReportShare(
            report_id=report_id,
            clinic_id=clinic_id,
            share_token=share_token,
            expires_at=expires_at,
        )
        self.session.add(share)
        await self.session.flush()
        return share

    async def get_active_share(self, share_token: str) -> ReportShare | None:
        return (
            await self.session.execute(
                select(ReportShare).where(
                    ReportShare.share_token == share_token,
                    ReportShare.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()

    async def touch_share(self, share: ReportShare) -> None:
        share.access_count += 1
        share.last_accessed_at = datetime.now(timezone.utc)
        await self.session.flush()
