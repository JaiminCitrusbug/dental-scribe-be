"""Auth request/response contracts with server-side validation."""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from src.constants.common import BLOCKED_EMAIL_DOMAINS, EMAIL_DOMAIN_EXCEPTIONS

# >=8 chars, at least one uppercase, one digit, one symbol.
_PASSWORD_RE = re.compile(r"^(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$")
_PASSWORD_HELP = (
    "Password must be at least 8 characters and include an uppercase letter, "
    "a number, and a symbol."
)


def _validate_email_domain(value: str) -> str:
    domain = value.split("@")[-1].lower()
    if domain in EMAIL_DOMAIN_EXCEPTIONS:
        return value.lower()
    if domain in BLOCKED_EMAIL_DOMAINS:
        raise ValueError("Disposable or test email domains are not allowed")
    return value.lower()


def _validate_password(value: str) -> str:
    if not _PASSWORD_RE.match(value):
        raise ValueError(_PASSWORD_HELP)
    return value


class RegisterRequest(BaseModel):
    clinic_name: str = Field(min_length=2, max_length=150)
    contact_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=64)

    @field_validator("email")
    @classmethod
    def _email_domain(cls, v: str) -> str:
        return _validate_email_domain(v)

    @field_validator("password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        return _validate_password(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=64)


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    password: str = Field(min_length=8, max_length=64)

    @field_validator("password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        return _validate_password(v)


class ProfileUpdateRequest(BaseModel):
    clinic_name: str = Field(min_length=2, max_length=150)
    contact_name: str = Field(min_length=2, max_length=120)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=64)

    @field_validator("password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        return _validate_password(v)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class ClinicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    clinic_name: str
    contact_name: str
    email: str
    is_verified: bool
    created_at: datetime
