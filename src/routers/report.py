"""Report endpoints + public shared-report view."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from config.db_connection import get_db_session
from src.application.auth.dependencies import get_current_clinic
from src.application.report.services import ReportAppServices
from src.constants.common import DEFAULT_PAGE, DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from src.domain.clinic.models import Clinic
from src.domain.report.models import Report, Summary
from src.infrastructure.custom_response import CustomResponse
from src.infrastructure.rate_limit import limiter
from src.schemas.report import ReportResponse

router = APIRouter(prefix="/reports", tags=["reports"])
public_router = APIRouter(prefix="/shared", tags=["shared"])


def _report_dict(report: Report, summary: Summary | None, extra: dict) -> dict:
    data = ReportResponse.model_validate(report).model_dump(mode="json")
    data["summary"] = summary.content if summary else None
    data.update(extra)
    return data


@router.post("/sessions/{session_id}/generate")
@limiter.limit("15/minute")
async def generate_report(
    request: Request,
    session_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    app = ReportAppServices(session)
    report, summary = await app.generate(clinic, session_id)
    extra = await app.enrich(clinic.id, report)
    return CustomResponse.success(_report_dict(report, summary, extra), "Report generated")


@router.post("/sessions/{session_id}/regenerate-summary")
@limiter.limit("15/minute")
async def regenerate_summary(
    request: Request,
    session_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    app = ReportAppServices(session)
    summary = await app.regenerate_summary(clinic, session_id)
    report, _ = await app.get_for_session(clinic, session_id)
    extra = await app.enrich(clinic.id, report)
    return CustomResponse.success(_report_dict(report, summary, extra), "Summary regenerated")


@router.post("/sessions/{session_id}/regenerate-care-report")
@limiter.limit("15/minute")
async def regenerate_care_report(
    request: Request,
    session_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    app = ReportAppServices(session)
    report, summary = await app.regenerate_report(clinic, session_id)
    extra = await app.enrich(clinic.id, report)
    return CustomResponse.success(_report_dict(report, summary, extra), "Care report regenerated")


@router.get("/sessions/{session_id}")
async def get_session_report(
    session_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    app = ReportAppServices(session)
    report, summary = await app.get_for_session(clinic, session_id)
    extra = await app.enrich(clinic.id, report)
    return CustomResponse.success(_report_dict(report, summary, extra))


@router.get("")
async def list_reports(
    page: int = Query(default=DEFAULT_PAGE, ge=1),
    page_size: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    app = ReportAppServices(session)
    items, total = await app.reports.list_reports(
        clinic.id, page, page_size, search, sort_by, order, date_from, date_to
    )
    data = []
    for report in items:
        extra = await app.enrich(clinic.id, report)
        summary = await app.reports.get_summary(report.scribe_session_id)
        data.append(_report_dict(report, summary, extra))
    meta = {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": math.ceil(total / page_size) if page_size else 0,
    }
    return CustomResponse.success(data, meta=meta)


@router.post("/{report_id}/share")
async def share_report(
    report_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    result = await ReportAppServices(session).create_share(clinic, report_id)
    return CustomResponse.success(result, "Share link created")


@public_router.get("/{token}")
async def public_report(
    token: str,
    session: AsyncSession = Depends(get_db_session),
):
    data = await ReportAppServices(session).public_view(token)
    return CustomResponse.success(data)
