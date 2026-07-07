"""Centralized JWT Bearer authentication dependency.

The single source of truth for API auth. Tokens are accepted ONLY via the
`Authorization: Bearer <token>` header. The auth slice extends `get_current_clinic`
to resolve the token subject to a Clinic ORM row; for now the dependency verifies
the token and returns its claims.
"""

from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.exceptions import HTTPException
from starlette.requests import Request

from src.infrastructure.security import decode_token
from src.utils.response_messages import Messages


class JWTBearer(HTTPBearer):
    """Centralized Bearer verifier. Returns the decoded JWT claims.

    Resolution of the claims to a Clinic record is done by the
    `get_current_clinic` dependency (application.auth.dependencies).
    """

    def __init__(self, auto_error: bool = True) -> None:
        super().__init__(auto_error=auto_error)

    async def __call__(self, request: Request) -> dict:  # type: ignore[override]
        credentials: HTTPAuthorizationCredentials | None = await super().__call__(request)
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(status_code=401, detail=Messages.NOT_AUTHENTICATED)
        return decode_token(credentials.credentials)
