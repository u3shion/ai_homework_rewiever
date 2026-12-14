from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.deps import CurrentAuth, DbSession
from app.core.config import settings
from app.core.exceptions import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    InvalidResetTokenError,
)
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    Message,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetRequested,
    RegistrationRequest,
    SessionRead,
)
from app.schemas.user import UserCreate
from app.services.identity import IdentityService

router = APIRouter()


def set_session_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.session_secure_cookie or settings.is_production,
        samesite="strict",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        httponly=True,
        secure=settings.session_secure_cookie or settings.is_production,
        samesite="strict",
        path="/",
    )


@router.post("/login", response_model=SessionRead)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> SessionRead:
    service = IdentityService(db)
    try:
        user = await service.authenticate(str(payload.email), payload.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        ) from exc
    raw_token = await service.create_session(user, request.headers.get("user-agent"))
    set_session_cookie(response, raw_token)
    return SessionRead(user=user)


@router.post("/register", response_model=SessionRead, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegistrationRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> SessionRead:
    service = IdentityService(db)
    try:
        user = await service.create_user(
            UserCreate(
                email=payload.email,
                full_name=payload.full_name,
                password=payload.password,
                role=payload.role,
            ),
            actor_user_id=None,
        )
    except EmailAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from exc
    raw_token = await service.create_session(user, request.headers.get("user-agent"))
    set_session_cookie(response, raw_token)
    return SessionRead(user=user)


@router.post("/logout", response_model=Message)
async def logout(request: Request, response: Response, db: DbSession) -> Message:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if raw_token:
        context = await IdentityService(db).get_auth_context(raw_token)
        await IdentityService(db).logout(
            raw_token, actor_user_id=context.user.id if context else None
        )
    clear_session_cookie(response)
    return Message(message="Logged out")


@router.get("/me", response_model=SessionRead)
async def me(context: CurrentAuth) -> SessionRead:
    return SessionRead(user=context.user)


@router.post("/change-password", response_model=Message)
async def change_password(
    payload: ChangePasswordRequest,
    context: CurrentAuth,
    response: Response,
    db: DbSession,
) -> Message:
    try:
        await IdentityService(db).change_password(
            context.user, payload.current_password, payload.new_password
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        ) from exc
    clear_session_cookie(response)
    return Message(message="Password changed. Sign in again.")


@router.post(
    "/password-reset/request",
    response_model=PasswordResetRequested,
    status_code=status.HTTP_202_ACCEPTED,
)
async def request_password_reset(
    payload: PasswordResetRequest, db: DbSession
) -> PasswordResetRequested:
    raw_token = await IdentityService(db).request_password_reset(str(payload.email))
    return PasswordResetRequested(
        message="If the account exists, password reset instructions have been created.",
        development_token=(
            raw_token
            if settings.expose_reset_token_in_response and not settings.is_production
            else None
        ),
    )


@router.post("/password-reset/confirm", response_model=Message)
async def confirm_password_reset(payload: PasswordResetConfirm, db: DbSession) -> Message:
    try:
        await IdentityService(db).confirm_password_reset(payload.token, payload.new_password)
    except InvalidResetTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset token is invalid or expired",
        ) from exc
    return Message(message="Password reset completed")
