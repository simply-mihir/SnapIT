"""
Keeps the Brevo API key from going stale.

Brevo disables any API key that goes 90 days without a request, however far
off its expiry date is. Password-reset mail may be rare, so this makes one
harmless read-only call (list blocked contacts, limit 1) when the service
starts and then once a day while it runs. Failures are only logged.
"""
import asyncio
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
INTERVAL_SECONDS = 24 * 3600
_ENDPOINT = "https://api.brevo.com/v3/smtp/blockedContacts"


async def ping_brevo() -> bool:
    """One authenticated read-only request. True if Brevo accepted the key."""
    if not settings.email_enabled:
        return False
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(
                _ENDPOINT,
                params={"limit": 1},
                headers={"api-key": settings.BREVO_API_KEY, "accept": "application/json"},
            )
    except Exception:
        logger.warning("Brevo keep-alive failed", exc_info=True)
        return False
    if resp.status_code != 200:
        logger.warning("Brevo keep-alive got HTTP %s: is the API key still valid?", resp.status_code)
        return False
    return True


async def run_keepalive_loop() -> None:
    while True:
        try:
            await ping_brevo()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Brevo keep-alive crashed; will retry next cycle")
        await asyncio.sleep(INTERVAL_SECONDS)
