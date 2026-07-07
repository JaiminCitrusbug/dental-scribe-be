"""Handler mapping request validation errors to the response envelope (422)."""

from fastapi.exceptions import RequestValidationError
from starlette.requests import Request
from starlette.responses import Response

from src.infrastructure.custom_response import CustomResponse
from src.utils.response_messages import Messages


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> Response:
    errors = [
        {
            "field": ".".join(str(part) for part in err.get("loc", []) if part != "body"),
            "message": err.get("msg", "Invalid value"),
        }
        for err in exc.errors()
    ]
    return CustomResponse.error(
        message=Messages.VALIDATION_ERROR, status_code=422, errors=errors
    )
