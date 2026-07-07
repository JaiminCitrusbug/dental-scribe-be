"""Clinic domain services - database operations only (no business rules)."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.clinic.models import Clinic


class ClinicDomainServices:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_email(self, email: str) -> Clinic | None:
        result = await self.session.execute(
            select(Clinic).where(Clinic.email == email.lower())
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, clinic_id: uuid.UUID) -> Clinic | None:
        return await self.session.get(Clinic, clinic_id)

    async def create(
        self, *, clinic_name: str, contact_name: str, email: str, password_hash: str
    ) -> Clinic:
        clinic = Clinic(
            clinic_name=clinic_name,
            contact_name=contact_name,
            email=email.lower(),
            password_hash=password_hash,
        )
        self.session.add(clinic)
        await self.session.flush()
        await self.session.refresh(clinic)
        return clinic

    async def set_password(self, clinic: Clinic, password_hash: str) -> None:
        clinic.password_hash = password_hash
        await self.session.flush()

    async def increment_token_version(self, clinic: Clinic) -> None:
        """Revoke all outstanding refresh tokens (e.g. on logout)."""
        clinic.token_version = (clinic.token_version or 0) + 1
        await self.session.flush()

    async def update_profile(
        self, clinic: Clinic, clinic_name: str, contact_name: str
    ) -> Clinic:
        clinic.clinic_name = clinic_name
        clinic.contact_name = contact_name
        await self.session.flush()
        await self.session.refresh(clinic)
        return clinic

    async def set_verified(self, clinic: Clinic, verified: bool = True) -> None:
        clinic.is_verified = verified
        await self.session.flush()
