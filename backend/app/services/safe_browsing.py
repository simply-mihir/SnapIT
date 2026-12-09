"""
Google Safe Browsing v4 lookup. Optional: disabled when no API key is set and
fails OPEN on any API error, so an outage there never blocks link creation.
"""
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
_ENDPOINT = "https://safebrowsing.googleapis.com/v4/threatMatches:find"


async def is_unsafe(url: str) -> bool:
    key = settings.SAFE_BROWSING_API_KEY
    if not key:
        return False
    body = {
        "client": {"clientId": "snapit", "clientVersion": "1.0"},
        "threatInfo": {
            "threatTypes": [
                "MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE",
                "POTENTIALLY_HARMFUL_APPLICATION",
            ],
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": url}],
        },
    }
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.post(_ENDPOINT, params={"key": key}, json=body)
        if resp.status_code != 200:
            logger.warning("Safe Browsing returned %s; allowing link", resp.status_code)
            return False
        return bool(resp.json().get("matches"))
    except Exception:
        logger.warning("Safe Browsing lookup failed; allowing link", exc_info=True)
        return False
