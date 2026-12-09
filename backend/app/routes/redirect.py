"""
Redirect route — the latency-sensitive hot path.

Lives at the app root (not /api) so short URLs look like https://host/abc123.
Click analytics are produced as Redis Stream events; a background consumer
materializes them into the click_events table asynchronously.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.exceptions import URLDisabledError, URLExpiredError, URLNotFoundError
from app.routes.deps import get_url_service
from app.services.event_producer import EventProducer, get_event_producer
from app.services.url_service import URLService

router = APIRouter(tags=["redirect"])

_PAGES = {
    403: ("Link paused", "The owner of this link has paused it. Try again later."),
    404: ("Link not found", "This short link does not exist. Check the address and try again."),
    410: ("Link expired", "This short link has expired and is no longer available."),
}


def _error(request: Request, code: int, detail: str):
    """Browsers get a small friendly page; API clients keep the JSON error."""
    if "text/html" in request.headers.get("accept", ""):
        title, msg = _PAGES.get(code, ("Unavailable", detail))
        html = (
            "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{title} · SnapIT</title>"
            "<body style=\"margin:0;min-height:100vh;display:grid;place-items:center;background:#faf8f3;"
            "color:#141414;font-family:Georgia,serif;text-align:center;padding:24px\">"
            f"<main><p style='letter-spacing:.3em;font:12px system-ui;text-transform:uppercase;color:#8a6d3b'>{code}</p>"
            f"<h1 style='font-size:44px;margin:.2em 0'>{title}</h1>"
            f"<p style='font:16px system-ui;color:#555;max-width:380px;margin:0 auto'>{msg}</p></main>"
        )
        return HTMLResponse(html, status_code=code)
    return None


def _fail(request: Request, code: int, detail: str):
    page = _error(request, code, detail)
    if page is not None:
        return page
    raise HTTPException(status_code=code, detail=detail)


@router.get(
    "/{short_id}",
    responses={
        302: {"description": "Redirect to original URL"},
        404: {"description": "Not found"},
        403: {"description": "Disabled by owner"},
        410: {"description": "Expired"},
    },
    include_in_schema=False,
)
async def redirect(
    short_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    service: URLService = Depends(get_url_service),
    producer: EventProducer = Depends(get_event_producer),
) -> RedirectResponse:
    """Resolve short_id → original_url and 302 redirect."""
    # Cheap path filter — favicon, paths with dots/slashes, oversized IDs.
    if not short_id or len(short_id) > 64 or "." in short_id or "/" in short_id:
        raise HTTPException(status_code=404, detail="Not found")

    try:
        original_url = await service.resolve(short_id)
    except URLNotFoundError:
        return _fail(request, 404, "Short URL not found")
    except URLDisabledError:
        return _fail(request, 403, "This link has been disabled by its owner")
    except URLExpiredError:
        return _fail(request, 410, "Short URL has expired")

    # Fire-and-forget analytics — publishes to Redis stream; consumer
    # processes asynchronously. Never blocks the redirect.
    background_tasks.add_task(
        producer.publish_click,
        short_id=short_id,
        user_agent=request.headers.get("user-agent"),
        referrer=request.headers.get("referer"),  # HTTP spec misspells it
    )

    return RedirectResponse(
        url=original_url,
        status_code=status.HTTP_302_FOUND,
    )