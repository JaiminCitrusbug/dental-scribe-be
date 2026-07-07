"""Auth endpoints. Thin - delegates to AuthAppServices."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from config.db_connection import get_db_session
from src.application.auth.dependencies import get_current_clinic
from src.application.auth.services import AuthAppServices
from src.domain.clinic.models import Clinic
from src.infrastructure.custom_response import CustomResponse
from src.schemas.auth import (
    ChangePasswordRequest,
    ClinicResponse,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from src.utils.response_messages import Messages

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/register", status_code=201)
async def register(
    payload: RegisterRequest, session: AsyncSession = Depends(get_db_session)
):
    clinic = await AuthAppServices(session).register(payload)
    return CustomResponse.success(
        data=ClinicResponse.model_validate(clinic).model_dump(mode="json"),
        message=Messages.REGISTERED,
        status_code=201,
    )


@router.post("/login")
async def login(payload: LoginRequest, session: AsyncSession = Depends(get_db_session)):
    service = AuthAppServices(session)
    clinic = await service.authenticate(payload.email, payload.password)
    return CustomResponse.success(
        data=service.create_tokens(clinic), message=Messages.LOGGED_IN
    )


@router.post("/refresh")
async def refresh(
    payload: RefreshRequest, session: AsyncSession = Depends(get_db_session)
):
    tokens = await AuthAppServices(session).refresh(payload.refresh_token)
    return CustomResponse.success(data=tokens, message=Messages.SUCCESS)


@router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest, session: AsyncSession = Depends(get_db_session)
):
    await AuthAppServices(session).forgot_password(payload.email)
    return CustomResponse.success(
        message="If an account exists for that email, a reset link has been sent."
    )


@router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordRequest, session: AsyncSession = Depends(get_db_session)
):
    await AuthAppServices(session).reset_password(payload.token, payload.password)
    return CustomResponse.success(message="Password updated successfully.")


@router.get("/me")
async def me(clinic: Clinic = Depends(get_current_clinic)):
    return CustomResponse.success(
        data=ClinicResponse.model_validate(clinic).model_dump(mode="json")
    )


@router.patch("/profile")
async def update_profile(
    payload: ProfileUpdateRequest,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    updated = await AuthAppServices(session).update_profile(
        clinic, payload.clinic_name, payload.contact_name
    )
    return CustomResponse.success(
        data=ClinicResponse.model_validate(updated).model_dump(mode="json"),
        message="Profile updated",
    )


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    await AuthAppServices(session).change_password(
        clinic, payload.current_password, payload.password
    )
    return CustomResponse.success(message="Password changed successfully")
