"""
Shared FastAPI dependencies: service factory, client IP extraction.
"""
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_session
from app.services.cache import CacheClient, get_cache
from app.services.url_service import URLService


async def get_url_service(
    db: AsyncSession = Depends(get_session),
    cache: CacheClient = Depends(get_cache),
) -> URLService:
    return URLService(db=db, cache=cache)


def get_client_ip(request: Request) -> str:
    """
    Determine the caller's IP without trusting client-supplied headers.

    Each proxy APPENDS the address it saw to X-Forwarded-For, so entries on the
    left can be forged by the client. With N trusted proxies the real client is
    the Nth entry from the right (settings.TRUSTED_PROXY_COUNT). If the header
    is shorter than that, fall back to the socket peer.
    """
    n = settings.TRUSTED_PROXY_COUNT
    xff = request.headers.get("x-forwarded-for")
    if n > 0 and xff:
        parts = [p.strip() for p in xff.split(",") if p.strip()]
        if len(parts) >= n:
            return parts[-n]
    return request.client.host if request.client else "unknown"


# ----- Auth dependencies -----

from typing import Optional  # noqa: E402

from fastapi import Header, HTTPException, status  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.security import decode_access_token  # noqa: E402
from app.models.user import User  # noqa: E402


async def get_optional_user(
    authorization: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_session),
) -> Optional[User]:
    """The signed-in user, or None for anonymous callers / bad tokens."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    decoded = decode_access_token(authorization[7:].strip())
    if decoded is None:
        return None
    user_id, token_version = decoded
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or user.token_version != token_version:
        return None  # unknown user, or the session was revoked
    return user


async def get_current_user(user: Optional[User] = Depends(get_optional_user)) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
