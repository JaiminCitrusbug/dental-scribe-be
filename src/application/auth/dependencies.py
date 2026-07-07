"""Auth dependencies resolving the verified JWT to the current Clinic."""

import uuid

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from config.db_connection import get_db_session
from src.domain.clinic.models import Clinic
from src.domain.clinic.services import ClinicDomainServices
from src.infrastructure.middlewares.auth_middleware import JWTBearer
from src.utils.response_messages import Messages


async def get_current_clinic(
    claims: dict = Depends(JWTBearer()),
    session: AsyncSession = Depends(get_db_session),
) -> Clinic:
    if claims.get("type") != "access":
        raise HTTPException(status_code=401, detail=Messages.INVALID_TOKEN)
    subject = claims.get("sub")
    if not subject:
        raise HTTPException(status_code=401, detail=Messages.INVALID_TOKEN)
    try:
        clinic_id = uuid.UUID(subject)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=Messages.INVALID_TOKEN) from exc

    clinic = await ClinicDomainServices(session).get_by_id(clinic_id)
    if clinic is None or not clinic.is_active:
        raise HTTPException(status_code=401, detail=Messages.NOT_AUTHENTICATED)
    return clinic
