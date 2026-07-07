"""Scribe domain services - DB operations for sessions and transcript segments."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.patient.models import Patient
from src.domain.scribe.models import ScribeSession, TranscriptSegment
from src.utils.dates import day_end_exclusive, day_start


class ScribeDomainServices:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_session(
        self,
        clinic_id: uuid.UUID,
        patient_id: uuid.UUID,
        procedure_type: str | None = None,
        title: str | None = None,
    ) -> ScribeSession:
        session = ScribeSession(
            clinic_id=clinic_id,
            patient_id=patient_id,
            procedure_type=procedure_type,
            title=title,
            status="recording",
            started_at=datetime.now(timezone.utc),
        )
        self.session.add(session)
        await self.session.flush()
        await self.session.refresh(session)
        return session

    async def get_session(
        self, clinic_id: uuid.UUID, session_id: uuid.UUID
    ) -> ScribeSession | None:
        result = await self.session.execute(
            select(ScribeSession).where(
                ScribeSession.id == session_id,
                ScribeSession.clinic_id == clinic_id,
                ScribeSession.is_active.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def list_sessions(
        self,
        clinic_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        patient_id: uuid.UUID | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        order: str = "desc",
        status: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> tuple[list[ScribeSession], int]:
        conditions = [ScribeSession.clinic_id == clinic_id, ScribeSession.is_active.is_(True)]
        if patient_id is not None:
            conditions.append(ScribeSession.patient_id == patient_id)
        if status:
            conditions.append(ScribeSession.status == status)
        df = day_start(date_from)
        dt = day_end_exclusive(date_to)
        if df is not None:
            conditions.append(ScribeSession.created_at >= df)
        if dt is not None:
            conditions.append(ScribeSession.created_at < dt)

        needs_patient = bool(search) or sort_by == "patient"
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
            "patient": [Patient.last_name, Patient.first_name],
            "status": [ScribeSession.status],
            "created_at": [ScribeSession.created_at],
        }.get(sort_by, [ScribeSession.created_at])

        count_stmt = select(func.count()).select_from(ScribeSession)
        list_stmt = select(ScribeSession)
        if needs_patient:
            count_stmt = count_stmt.join(Patient, Patient.id == ScribeSession.patient_id)
            list_stmt = list_stmt.join(Patient, Patient.id == ScribeSession.patient_id)

        total = await self.session.scalar(count_stmt.where(*conditions))
        result = await self.session.execute(
            list_stmt.where(*conditions)
            .order_by(*[direction(c) for c in sort_columns])
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), int(total or 0)

    async def count_since(self, clinic_id: uuid.UUID, since: datetime) -> int:
        total = await self.session.scalar(
            select(func.count())
            .select_from(ScribeSession)
            .where(
                ScribeSession.clinic_id == clinic_id,
                ScribeSession.is_active.is_(True),
                ScribeSession.created_at >= since,
            )
        )
        return int(total or 0)

    async def append_segment(
        self,
        scribe_session_id: uuid.UUID,
        sequence_index: int,
        content: str,
        speaker_label: str | None = None,
        start_time: float | None = None,
        end_time: float | None = None,
        word_count: int | None = None,
    ) -> TranscriptSegment:
        segment = TranscriptSegment(
            scribe_session_id=scribe_session_id,
            sequence_index=sequence_index,
            content=content,
            speaker_label=speaker_label,
            start_time=start_time,
            end_time=end_time,
            word_count=word_count,
        )
        self.session.add(segment)
        await self.session.flush()
        return segment

    async def get_segments(self, scribe_session_id: uuid.UUID) -> list[TranscriptSegment]:
        result = await self.session.execute(
            select(TranscriptSegment)
            .where(
                TranscriptSegment.scribe_session_id == scribe_session_id,
                TranscriptSegment.is_active.is_(True),
            )
            .order_by(TranscriptSegment.sequence_index.asc())
        )
        return list(result.scalars().all())

    async def update_status(self, session: ScribeSession, status: str) -> None:
        session.status = status
        await self.session.flush()

    async def set_procedure_type(self, session: ScribeSession, procedure_type: str | None) -> None:
        session.procedure_type = procedure_type
        await self.session.flush()

    async def segment_count(self, scribe_session_id: uuid.UUID) -> int:
        total = await self.session.scalar(
            select(func.count())
            .select_from(TranscriptSegment)
            .where(
                TranscriptSegment.scribe_session_id == scribe_session_id,
                TranscriptSegment.is_active.is_(True),
            )
        )
        return int(total or 0)

    async def append_audio_key(self, session: ScribeSession, key: str) -> None:
        keys = list(session.audio_keys or [])
        keys.append(key)
        session.audio_keys = keys
        await self.session.flush()

    async def save_transcript(
        self, session: ScribeSession, transcript_text: str, completed: bool
    ) -> None:
        session.transcript_text = transcript_text
        if completed:
            session.status = "completed"
            session.completed_at = datetime.now(timezone.utc)
        await self.session.flush()

    async def add_duration(self, session: ScribeSession, seconds: int) -> None:
        """Accumulate recorded seconds across recording sittings (parts)."""
        session.duration_seconds = (session.duration_seconds or 0) + max(0, int(seconds))
        await self.session.flush()

    async def avg_duration_seconds(self, clinic_id: uuid.UUID) -> float:
        avg = await self.session.scalar(
            select(func.avg(ScribeSession.duration_seconds)).where(
                ScribeSession.clinic_id == clinic_id,
                ScribeSession.is_active.is_(True),
                ScribeSession.duration_seconds.isnot(None),
                ScribeSession.duration_seconds > 0,
            )
        )
        return float(avg or 0)

    async def soft_delete(self, session: ScribeSession) -> None:
        session.is_active = False
        await self.session.flush()

    async def finalize(
        self, session: ScribeSession, transcript_text: str, duration_seconds: int | None = None
    ) -> None:
        session.status = "completed"
        session.transcript_text = transcript_text
        session.duration_seconds = duration_seconds
        session.completed_at = datetime.now(timezone.utc)
        await self.session.flush()
