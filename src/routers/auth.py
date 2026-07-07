"""Auth endpoints. Thin - delegates to AuthAppServices.

The refresh token is delivered as an httpOnly cookie (not readable by JS), scoped
to the auth routes. The access token is returned in the body and kept in memory
by the client.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from config.db_connection import get_db_session
from config.env_config import settings
from src.application.auth.dependencies import get_current_clinic
from src.application.auth.services import AuthAppServices
from src.domain.clinic.models import Clinic
from src.infrastructure.custom_response import CustomResponse
from src.infrastructure.rate_limit import limiter
from src.schemas.auth import (
    ChangePasswordRequest,
    ClinicResponse,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from src.utils.response_messages import Messages

router = APIRouter(prefix="/auth", tags=["authentication"])

_COOKIE_PATH = f"{settings.api_v1_prefix}/auth"


def _set_refresh_cookie(resp: JSONResponse, refresh_token: str) -> None:
    resp.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_expire_minutes * 60,
        path=_COOKIE_PATH,
        domain=settings.cookie_domain,
    )


def _clear_refresh_cookie(resp: JSONResponse) -> None:
    resp.delete_cookie(
        key=settings.refresh_cookie_name,
        path=_COOKIE_PATH,
        domain=settings.cookie_domain,
    )


@router.post("/register", status_code=201)
@limiter.limit("5/minute")
async def register(
    request: Request,
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db_session),
):
    clinic = await AuthAppServices(session).register(payload)
    return CustomResponse.success(
        data=ClinicResponse.model_validate(clinic).model_dump(mode="json"),
        message=Messages.REGISTERED,
        status_code=201,
    )


@router.post("/login")
@limiter.limit("10/minute")
async def login(
    request: Request,
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db_session),
):
    service = AuthAppServices(session)
    clinic = await service.authenticate(payload.email, payload.password)
    tokens = service.create_tokens(clinic)
    resp = CustomResponse.success(
        data={"access_token": tokens["access_token"], "token_type": "bearer"},
        message=Messages.LOGGED_IN,
    )
    _set_refresh_cookie(resp, tokens["refresh_token"])
    return resp


@router.post("/refresh")
@limiter.limit("30/minute")
async def refresh(request: Request, session: AsyncSession = Depends(get_db_session)):
    token = request.cookies.get(settings.refresh_cookie_name)
    if not token:
        return CustomResponse.error(message=Messages.INVALID_TOKEN, status_code=401)
    tokens = await AuthAppServices(session).refresh(token)
    resp = CustomResponse.success(
        data={"access_token": tokens["access_token"], "token_type": "bearer"},
        message=Messages.SUCCESS,
    )
    _set_refresh_cookie(resp, tokens["refresh_token"])
    return resp


@router.post("/logout")
async def logout(request: Request, session: AsyncSession = Depends(get_db_session)):
    # Revoke via the refresh cookie (works even if the access token has expired).
    token = request.cookies.get(settings.refresh_cookie_name)
    await AuthAppServices(session).logout_by_refresh(token)
    resp = CustomResponse.success(message="Logged out")
    _clear_refresh_cookie(resp)
    return resp


@router.post("/forgot-password")
@limiter.limit("5/minute")
async def forgot_password(
    request: Request,
    payload: ForgotPasswordRequest,
    session: AsyncSession = Depends(get_db_session),
):
    await AuthAppServices(session).forgot_password(payload.email)
    return CustomResponse.success(
        message="If an account exists for that email, a reset link has been sent."
    )


@router.post("/reset-password")
@limiter.limit("10/minute")
async def reset_password(
    request: Request,
    payload: ResetPasswordRequest,
    session: AsyncSession = Depends(get_db_session),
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
