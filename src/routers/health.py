"""Health + integration-mode inspection endpoints."""

from fastapi import APIRouter

from config.env_config import settings
from src.infrastructure.custom_response import CustomResponse
from src.utils.response_messages import Messages

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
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
