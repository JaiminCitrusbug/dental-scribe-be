"""Auth business orchestration."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from config.env_config import settings
from src.domain.clinic.models import Clinic
from src.domain.clinic.services import ClinicDomainServices
from src.infrastructure.emailer import EmailMessage, send_email
from src.infrastructure.security import (
    create_access_token,
    create_email_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from src.schemas.auth import RegisterRequest
from src.utils.logging_config import get_logger
from src.utils.response_messages import Messages

logger = get_logger()


class AuthAppServices:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.clinics = ClinicDomainServices(session)

    async def register(self, data: RegisterRequest) -> Clinic:
        existing = await self.clinics.get_by_email(data.email)
        if existing is not None:
            raise HTTPException(status_code=409, detail=Messages.EMAIL_ALREADY_REGISTERED)

        clinic = await self.clinics.create(
            clinic_name=data.clinic_name,
            contact_name=data.contact_name,
            email=data.email,
            password_hash=hash_password(data.password),
        )

        if settings.enable_emails:
            await self._send_verification(clinic)
        return clinic

    async def authenticate(self, email: str, password: str) -> Clinic:
        clinic = await self.clinics.get_by_email(email)
        if clinic is None or not verify_password(password, clinic.password_hash):
            raise HTTPException(status_code=401, detail=Messages.INVALID_CREDENTIALS)
        if not clinic.is_active:
            raise HTTPException(status_code=403, detail="Account is deactivated")
        return clinic

    @staticmethod
    def create_tokens(clinic: Clinic) -> dict[str, str]:
        subject = str(clinic.id)
        return {
            "access_token": create_access_token(subject),
            "refresh_token": create_refresh_token(subject, clinic.token_version),
            "token_type": "bearer",
        }

    async def refresh(self, refresh_token: str) -> dict[str, str]:
        claims = decode_token(refresh_token)
        if claims.get("type") != "refresh":
            raise HTTPException(status_code=401, detail=Messages.INVALID_TOKEN)
        clinic = await self.clinics.get_by_id(uuid.UUID(claims["sub"]))
        if clinic is None or not clinic.is_active:
            raise HTTPException(status_code=401, detail=Messages.INVALID_TOKEN)
        # Reject refresh tokens issued before the last logout (revocation).
        if claims.get("ver") != clinic.token_version:
            raise HTTPException(status_code=401, detail=Messages.INVALID_TOKEN)
        return self.create_tokens(clinic)

    async def logout_by_refresh(self, refresh_token: str | None) -> None:
        """Revoke all refresh tokens for the clinic identified by this token."""
        if not refresh_token:
            return
        try:
            claims = decode_token(refresh_token)
        except HTTPException:
            return
        if claims.get("type") != "refresh":
            return
        clinic = await self.clinics.get_by_id(uuid.UUID(claims["sub"]))
        if clinic is not None:
            await self.clinics.increment_token_version(clinic)

    async def forgot_password(self, email: str) -> None:
        clinic = await self.clinics.get_by_email(email)
        # Do not reveal whether the account exists.
        if clinic is None:
            return
        token = create_email_token(clinic.email, "password_reset", minutes=30)
        reset_link = f"{settings.frontend_url}/reset-password?token={token}"
        await send_email(
            EmailMessage(
                to=clinic.email,
                subject="Reset your DentalScribe password",
                body=f"Use this link to reset your password (valid 30 minutes):\n{reset_link}",
            )
        )

    async def reset_password(self, token: str, new_password: str) -> None:
        claims = decode_token(token)
        if claims.get("type") != "password_reset" or "email" not in claims:
            raise HTTPException(status_code=400, detail=Messages.INVALID_TOKEN)
        clinic = await self.clinics.get_by_email(claims["email"])
        if clinic is None:
            raise HTTPException(status_code=400, detail=Messages.INVALID_TOKEN)
        await self.clinics.set_password(clinic, hash_password(new_password))

    async def update_profile(
        self, clinic: Clinic, clinic_name: str, contact_name: str
    ) -> Clinic:
        return await self.clinics.update_profile(clinic, clinic_name, contact_name)

    async def change_password(
        self, clinic: Clinic, current_password: str, new_password: str
    ) -> None:
        if not verify_password(current_password, clinic.password_hash):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        await self.clinics.set_password(clinic, hash_password(new_password))

    async def _send_verification(self, clinic: Clinic) -> None:
        token = create_email_token(clinic.email, "verification", minutes=60 * 24)
        link = f"{settings.frontend_url}/verify?token={token}"
        await send_email(
            EmailMessage(
                to=clinic.email,
                subject="Verify your DentalScribe account",
                body=f"Welcome! Verify your account:\n{link}",
            )
        )
