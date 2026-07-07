"""Catch-all middleware turning unhandled exceptions into a 500 envelope."""

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from src.infrastructure.custom_response import CustomResponse
from src.utils.logging_config import get_logger
from src.utils.response_messages import Messages

logger = get_logger()


class CustomErrorHandlingMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        try:
            return await call_next(request)
        except Exception:  # noqa: BLE001 - top-level safety net
            logger.exception("Unhandled error on %s %s", request.method, request.url.path)
            return CustomResponse.error(
                message=Messages.INTERNAL_ERROR, status_code=500
            )
