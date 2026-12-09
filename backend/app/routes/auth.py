"""
Optional-account endpoints: register, login, Google login, me.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AuthError, RateLimitExceededError, UserExistsError
from app.core.security import create_access_token
from app.db.database import get_session
from app.models.user import User
from app.routes.deps import get_client_ip, get_current_user
from app.schemas.auth import (
    AuthResponse,
    EmailRequest,
    GoogleLoginRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenRequest,
    UserOut,
)
from app.services import email_service
from app.services.auth_service import AuthService
from app.services.cache import CacheClient, get_cache
from app.services.rate_limiter import RateLimiter

router = APIRouter(prefix="/api/auth", tags=["auth"])


async def _limit(request: Request, cache: CacheClient, account: str | None = None) -> None:
    """
    Throttle credential attempts (brute-force protection): per IP, and, when an
    account name is known, per account too, so rotating IPs does not help.
    """
    limiter = RateLimiter(
        cache=cache,
        max_requests=settings.AUTH_RATE_LIMIT_MAX_REQUESTS,
        window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
    )
    try:
        await limiter.check(f"auth:{get_client_ip(request)}")
        if account:
            await limiter.check(f"authuser:{account.strip().lower()[:64]}")
    except RateLimitExceededError as e:
        raise HTTPException(
            status_code=429, detail=str(e), headers={"Retry-After": str(e.retry_after)}
        )


def _auth_response(user: User) -> AuthResponse:
    return AuthResponse(
        access_token=create_access_token(user.id, user.token_version),
        user=UserOut.model_validate(user),
    )


@router.get("/config")
async def auth_config() -> dict:
    """Lets the frontend know whether to render the Google button."""
    return {
        "google_client_id": settings.GOOGLE_CLIENT_ID or None,
        "email_enabled": settings.email_enabled,
    }


@router.post("/register", response_model=AuthResponse, status_code=201)
async def register(
    payload: RegisterRequest,
    request: Request,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_session),
    cache: CacheClient = Depends(get_cache),
) -> AuthResponse:
    await _limit(request, cache, payload.username)
    service = AuthService(db)
    try:
        user = await service.register(payload.username, payload.password)
    except UserExistsError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if payload.email and settings.email_enabled:
        # The address is only stored once the owner clicks the emailed link.
        background.add_task(
            email_service.send_verification_email, payload.email, service.verification_token(user, payload.email)
        )
    return _auth_response(user)


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_session),
    cache: CacheClient = Depends(get_cache),
) -> AuthResponse:
    await _limit(request, cache, payload.username)
    try:
        user = await AuthService(db).login(payload.username, payload.password)
    except AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    return _auth_response(user)


@router.post("/google", response_model=AuthResponse)
async def google_login(
    payload: GoogleLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_session),
    cache: CacheClient = Depends(get_cache),
) -> AuthResponse:
    await _limit(request, cache)
    try:
        user = await AuthService(db).login_with_google(payload.credential)
    except AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    return _auth_response(user)


async def _mail_limit(cache: CacheClient, address: str) -> bool:
    """At most 3 emails per address per hour. True = allowed."""
    try:
        await RateLimiter(cache=cache, max_requests=3, window_seconds=3600).check(f"mail:{address.lower()}")
        return True
    except RateLimitExceededError:
        return False


@router.post("/email", status_code=202)
async def add_email(
    payload: EmailRequest,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
    cache: CacheClient = Depends(get_cache),
) -> dict:
    """Start confirming an email address for the signed-in account."""
    if not settings.email_enabled:
        raise HTTPException(status_code=503, detail="Email is not set up on this server.")
    await _limit(request, cache, f"user{user.id}")
    service = AuthService(db)
    other = await service.find_by_email(payload.email)
    if other is not None and other.id != user.id:
        raise HTTPException(status_code=409, detail="That email address is already used by another account.")
    if not await _mail_limit(cache, payload.email):
        raise HTTPException(status_code=429, detail="Too many emails sent to that address. Try again later.")
    background.add_task(
        email_service.send_verification_email, payload.email, service.verification_token(user, payload.email)
    )
    return {"status": "sent"}


@router.post("/verify-email", response_model=UserOut)
async def verify_email(
    payload: TokenRequest, request: Request,
    db: AsyncSession = Depends(get_session), cache: CacheClient = Depends(get_cache),
) -> UserOut:
    await _limit(request, cache)
    try:
        user = await AuthService(db).verify_email(payload.token)
    except AuthError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return UserOut.model_validate(user)


@router.post("/forgot-password", status_code=202)
async def forgot_password(
    payload: EmailRequest,
    request: Request,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_session),
    cache: CacheClient = Depends(get_cache),
) -> dict:
    """
    Always answers 202 with the same body, whether or not the address belongs
    to an account, so it cannot be used to find out who is registered.
    """
    await _limit(request, cache, payload.email)
    if settings.email_enabled:
        service = AuthService(db)
        user = await service.find_by_email(payload.email)
        if user is not None and await _mail_limit(cache, payload.email):
            background.add_task(email_service.send_reset_email, payload.email, service.reset_token(user))
    return {"status": "If that address belongs to an account, a reset link is on its way."}


@router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordRequest, request: Request,
    db: AsyncSession = Depends(get_session), cache: CacheClient = Depends(get_cache),
) -> dict:
    await _limit(request, cache)
    try:
        await AuthService(db).reset_password(payload.token, payload.password)
    except AuthError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"status": "Password updated. You can sign in now."}


@router.post("/logout-all", status_code=204)
async def logout_all(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> None:
    """Revoke every session of this account (all existing tokens stop working)."""
    user.token_version += 1
    db.add(user)
    await db.commit()


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)
