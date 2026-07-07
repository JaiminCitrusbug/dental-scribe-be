"""Standard API response envelope: {data, meta, errors, message}.

Every endpoint returns through this helper (except file downloads, streams,
and token/auth responses documented as exceptions).
"""

from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse


class CustomResponse:
    @staticmethod
    def success(
        data: Any = None,
        message: str = "Success",
        status_code: int = 200,
        meta: dict[str, Any] | None = None,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status_code,
            content=jsonable_encoder(
                {"data": data, "meta": meta, "errors": None, "message": message}
            ),
        )

    @staticmethod
    def error(
        message: str = "Error",
        status_code: int = 400,
        errors: list[dict[str, Any]] | None = None,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status_code,
            content=jsonable_encoder(
                {
                    "data": None,
                    "meta": None,
                    "errors": errors or [{"message": message}],
                    "message": message,
                }
            ),
        )
