"""Health + integration-mode inspection endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from config.db_connection import get_db_session
from config.env_config import settings
from src.infrastructure.custom_response import CustomResponse
from src.utils.response_messages import Messages

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    """Liveness: cheap, never touches the DB."""
    return CustomResponse.success(
        data={
            "status": "ok",
            "app": settings.app_name,
            "environment": settings.environment,
            "active_env": settings.active_env,
            "emails_enabled": settings.enable_emails,
            "database_configured": settings.database_url is not None,
        },
        message=Messages.HEALTHY,
    )


@router.get("/ready")
async def ready(session: AsyncSession = Depends(get_db_session)):
    """Readiness: verifies the database is reachable (503 if not)."""
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unreachable") from exc
    return CustomResponse.success(data={"status": "ready"}, message="Ready")
