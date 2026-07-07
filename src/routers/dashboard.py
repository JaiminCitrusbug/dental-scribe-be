"""Dashboard endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from config.db_connection import get_db_session
from src.application.auth.dependencies import get_current_clinic
from src.application.dashboard.services import DashboardAppServices
from src.domain.clinic.models import Clinic
from src.infrastructure.custom_response import CustomResponse

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
async def summary(
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    data = await DashboardAppServices(session).summary(clinic)
    return CustomResponse.success(data)
