"""Handler mapping Starlette/FastAPI HTTPException to the response envelope."""

from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from src.infrastructure.custom_response import CustomResponse


async def http_exception_handler(request: Request, exc: HTTPException) -> Response:
    return CustomResponse.error(message=str(exc.detail), status_code=exc.status_code)
