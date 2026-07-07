"""Security primitives: password hashing + JWT encode/decode.

Transport/crypto concern (infrastructure). Application services use these; the
auth middleware uses `decode_token`. All token config comes from settings.
"""

from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext
from starlette.exceptions import HTTPException

from config.env_config import settings
from src.utils.response_messages import Messages

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return _pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _pwd_context.verify(password, password_hash)


def _encode(claims: dict, expires_delta: timedelta) -> str:
    payload = claims.copy()
    payload["exp"] = datetime.now(timezone.utc) + expires_delta
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(subject: str) -> str:
    return _encode(
        {"sub": subject, "type": "access"},
        timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(subject: str, version: int = 0) -> str:
    return _encode(
        {"sub": subject, "type": "refresh", "ver": version},
        timedelta(minutes=settings.refresh_token_expire_minutes),
    )


def create_email_token(email: str, purpose: str, minutes: int = 60) -> str:
    return _encode({"email": email, "type": purpose}, timedelta(minutes=minutes))


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise HTTPException(status_code=401, detail=Messages.INVALID_TOKEN) from exc
