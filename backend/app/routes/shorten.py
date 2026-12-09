"""
Shortening + analytics routes (mounted under /api).
"""
import hashlib
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import settings
from app.core.exceptions import (
    AliasTakenError,
    InvalidAliasError,
    InvalidURLError,
    RateLimitExceededError,
    URLDisabledError,
    URLNotFoundError,
)
from typing import Optional

from app.models.user import User
from app.routes.deps import (
    get_client_ip,
    get_current_user,
    get_optional_user,
    get_url_service,
)
from app.schemas.url import ShortenRequest, ShortenResponse, URLAnalytics
from app.services.cache import CacheClient, get_cache
from app.services.rate_limiter import RateLimiter, get_rate_limiter
from app.services.url_service import URLService

from app.schemas.url import (
    BreakdownItem,
    ClickEventSummary,
    ShortenRequest,
    ShortenResponse,
    URLAnalytics,
)
from app.models.click_event import ClickEvent

router = APIRouter(prefix="/api", tags=["urls"])


@router.post(
    "/shorten",
    response_model=ShortenResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"description": "Invalid URL or alias"},
        409: {"description": "Alias already taken"},
        429: {"description": "Rate limit exceeded"},
    },
)
async def shorten(
    payload: ShortenRequest,
    request: Request,
    service: URLService = Depends(get_url_service),
    cache: CacheClient = Depends(get_cache),
    user: Optional[User] = Depends(get_optional_user),
) -> ShortenResponse:
    """Create a new short URL."""
    # Rate-limit per IP before doing any DB work.
    client_ip = get_client_ip(request)
    if settings.CLIENT_IP_DEBUG:
        h = request.headers
        logging.getLogger("clientip").warning(
            "clientip chosen=%s xff=%r peer=%s cf=%r tci=%r xri=%r",
            client_ip, h.get("x-forwarded-for"), request.client.host if request.client else None,
            h.get("cf-connecting-ip"), h.get("true-client-ip"), h.get("x-real-ip"),
        )
    limiter = get_rate_limiter(cache)
    try:
        await limiter.check(client_ip)
    except RateLimitExceededError as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(e),
            headers={"Retry-After": str(e.retry_after)},
        )

    try:
        url = await service.create_short_url(
            original_url=str(payload.original_url),
            custom_alias=payload.custom_alias,
            expires_in_seconds=payload.expires_in_seconds(),
            user_id=user.id if user else None,
        )
    except InvalidURLError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except InvalidAliasError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except AliasTakenError as e:
        raise HTTPException(status_code=409, detail=str(e))

    return ShortenResponse(
        short_id=url.short_id,
        short_url=f"{settings.BASE_URL.rstrip('/')}/{url.short_id}",
        original_url=url.original_url,
        custom_alias=url.custom_alias,
        created_at=url.created_at,
        expires_at=url.expires_at,
        claim_token=getattr(url, "claim_token", None),
    )


@router.get(
    "/analytics/{short_id}",
    response_model=URLAnalytics,
    responses={404: {"description": "Short URL not found"}},
)
async def analytics(
    short_id: str,
    service: URLService = Depends(get_url_service),
    user: Optional[User] = Depends(get_optional_user),
) -> URLAnalytics:
    """
    Click count, timestamps, and breakdowns for a short link.

    Links owned by an account: only the owner can see analytics (anyone else
    gets 404, so existence is not leaked). Anonymous links have no owner, so
    they stay readable, but only as aggregate counts, with no referrers or
    per-click events.
    """
    try:
        url = await service.get_analytics(short_id)
    except URLNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    if url.user_id is not None and (user is None or user.id != url.user_id):
        raise HTTPException(status_code=404, detail=f"Short URL '{short_id}' not found.")
    detailed = url.user_id is not None

    # Aggregations from click_events
    by_device = await service.get_click_breakdown(short_id, ClickEvent.device, limit=10)
    by_browser = await service.get_click_breakdown(short_id, ClickEvent.browser, limit=10)
    by_os = await service.get_click_breakdown(short_id, ClickEvent.os, limit=10)
    by_referrer = await service.get_click_breakdown(short_id, ClickEvent.referrer, limit=5) if detailed else []
    recent_clicks = await service.get_recent_clicks(short_id, limit=10) if detailed else []

    return URLAnalytics(
        short_id=url.short_id,
        original_url=url.original_url,
        click_count=url.click_count,
        created_at=url.created_at,
        last_accessed_at=url.last_accessed_at,
        expires_at=url.expires_at,
        is_expired=url.is_expired(),
        by_device=[BreakdownItem(label=lbl, count=n) for lbl, n in by_device],
        by_browser=[BreakdownItem(label=lbl, count=n) for lbl, n in by_browser],
        by_os=[BreakdownItem(label=lbl, count=n) for lbl, n in by_os],
        by_referrer=[BreakdownItem(label=lbl, count=n) for lbl, n in by_referrer],
        recent_clicks=[ClickEventSummary.model_validate(c) for c in recent_clicks],
    )


# ----- Accounts: history + pause/resume (signed-in users only) -----

from app.schemas.auth import (  # noqa: E402
    ClaimRequest,
    ClaimResponse,
    LinkListResponse,
    LinkOut,
    LinkUpdateRequest,
    ReportRequest,
)


def _link_out(url) -> LinkOut:
    return LinkOut(
        short_id=url.short_id,
        short_url=f"{settings.BASE_URL.rstrip('/')}/{url.short_id}",
        original_url=url.original_url,
        custom_alias=url.custom_alias,
        created_at=url.created_at,
        expires_at=url.expires_at,
        click_count=url.click_count,
        last_accessed_at=url.last_accessed_at,
        is_active=url.is_active,
        is_expired=url.is_expired(),
        is_blocked=url.is_blocked,
    )


@router.get("/me/links", response_model=LinkListResponse)
async def my_links(
    limit: int = 100,
    offset: int = 0,
    user: User = Depends(get_current_user),
    service: URLService = Depends(get_url_service),
) -> LinkListResponse:
    """All links created by the signed-in user, newest first."""
    limit = max(1, min(limit, 200))
    items, total = await service.list_user_links(user.id, limit=limit, offset=max(0, offset))
    return LinkListResponse(items=[_link_out(u) for u in items], total=total)


@router.patch("/links/{short_id}", response_model=LinkOut)
async def update_link(
    short_id: str,
    payload: LinkUpdateRequest,
    user: User = Depends(get_current_user),
    service: URLService = Depends(get_url_service),
) -> LinkOut:
    """Pause (`is_active: false`) or resume (`true`) one of your links."""
    try:
        url = await service.set_active(short_id, user.id, payload.is_active)
    except URLNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except URLDisabledError as e:
        raise HTTPException(status_code=403, detail=str(e))
    return _link_out(url)


@router.post("/links/claim", response_model=ClaimResponse)
async def claim_links(
    payload: ClaimRequest,
    user: User = Depends(get_current_user),
    service: URLService = Depends(get_url_service),
) -> ClaimResponse:
    """Attach links you created anonymously (proved by their claim tokens) to your account."""
    claimed = await service.claim_links(user.id, [(c.short_id, c.token) for c in payload.claims])
    return ClaimResponse(claimed=claimed)


@router.post("/report", status_code=202)
async def report_link(
    payload: ReportRequest,
    request: Request,
    service: URLService = Depends(get_url_service),
    cache: CacheClient = Depends(get_cache),
) -> dict:
    """Report a short link as abusive. Anyone can; rate-limited per IP."""
    ip = get_client_ip(request)
    limiter = RateLimiter(
        cache=cache,
        max_requests=settings.REPORT_RATE_LIMIT_MAX_REQUESTS,
        window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
    )
    try:
        await limiter.check(f"report:{ip}")
    except RateLimitExceededError as e:
        raise HTTPException(status_code=429, detail=str(e), headers={"Retry-After": str(e.retry_after)})
    reporter = hashlib.sha256(f"{settings.JWT_SECRET}:{ip}".encode()).hexdigest()[:32]
    try:
        await service.report_link(payload.short_id.strip(), payload.reason, payload.details, reporter)
    except URLNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"status": "received"}


@router.delete("/links/{short_id}", status_code=204)
async def delete_link(
    short_id: str,
    user: User = Depends(get_current_user),
    service: URLService = Depends(get_url_service),
) -> None:
    """Permanently delete one of your links."""
    try:
        await service.delete_link(short_id, user.id)
    except URLNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
