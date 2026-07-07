"""Patient endpoints (thin). All scoped to the authenticated clinic."""

import math
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from config.db_connection import get_db_session
from src.application.auth.dependencies import get_current_clinic
from src.application.patient.services import PatientAppServices
from src.constants.common import DEFAULT_PAGE, DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from src.domain.clinic.models import Clinic
from src.domain.patient.models import Patient
from src.infrastructure.custom_response import CustomResponse
from src.schemas.patient import PatientCreate, PatientResponse, PatientUpdate
from src.utils.response_messages import Messages

router = APIRouter(prefix="/patients", tags=["patients"])


def _serialize(patient: Patient) -> dict:
    return PatientResponse.model_validate(patient).model_dump(mode="json")


@router.post("", status_code=201)
async def create_patient(
    payload: PatientCreate,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    patient = await PatientAppServices(session).create(clinic, payload)
    return CustomResponse.success(_serialize(patient), Messages.CREATED, 201)


@router.get("")
async def list_patients(
    search: str | None = Query(default=None),
    page: int = Query(default=DEFAULT_PAGE, ge=1),
    page_size: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    sort_by: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    items, total = await PatientAppServices(session).list(
        clinic, search, page, page_size, sort_by, order, date_from, date_to
    )
    meta = {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": math.ceil(total / page_size) if page_size else 0,
    }
    return CustomResponse.success([_serialize(p) for p in items], meta=meta)


@router.get("/{patient_id}")
async def get_patient(
    patient_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    patient = await PatientAppServices(session).get(clinic, patient_id)
    return CustomResponse.success(_serialize(patient))


@router.put("/{patient_id}")
async def update_patient(
    patient_id: uuid.UUID,
    payload: PatientUpdate,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    patient = await PatientAppServices(session).update(clinic, patient_id, payload)
    return CustomResponse.success(_serialize(patient), "Patient updated")


@router.delete("/{patient_id}")
async def delete_patient(
    patient_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    await PatientAppServices(session).delete(clinic, patient_id)
    return CustomResponse.success(message="Patient removed")
