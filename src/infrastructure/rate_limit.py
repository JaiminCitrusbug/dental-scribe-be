"""Rate limiting (slowapi).

Per-client (IP) limits on abuse-prone endpoints: auth (brute force) and the
LLM/transcription endpoints (cost abuse).

Notes for production:
  - Storage is in-memory per worker. With multiple workers/instances, point slowapi
    at Redis (storage_uri="redis://...") or enforce limits at the API gateway.
  - Behind a reverse proxy, the client IP is the proxy's unless X-Forwarded-For is
    trusted; run uvicorn/gunicorn with --proxy-headers/--forwarded-allow-ips.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request
from starlette.responses import Response

from src.infrastructure.custom_response import CustomResponse

limiter = Limiter(key_func=get_remote_address)


def rate_limit_handler(request: Request, exc) -> Response:
    return CustomResponse.error(
        message="Too many requests. Please slow down and try again shortly.",
        status_code=429,
    )
