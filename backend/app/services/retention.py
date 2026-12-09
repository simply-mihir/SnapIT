"""
Data retention: periodically delete old click events so the free-tier
Postgres (500 MB) cannot fill up with analytics rows.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete

from app.core.config import settings
from app.models.click_event import ClickEvent

logger = logging.getLogger(__name__)
INTERVAL_SECONDS = 24 * 3600


async def purge_old_clicks() -> int:
    """Delete click events older than CLICK_RETENTION_DAYS. Returns rows deleted."""
    if settings.CLICK_RETENTION_DAYS <= 0:
        return 0
    from app.db import database as db  # late import: tests swap the session factory

    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.CLICK_RETENTION_DAYS)
    async with db.AsyncSessionLocal() as session:
        result = await session.execute(delete(ClickEvent).where(ClickEvent.occurred_at < cutoff))
        await session.commit()
    return result.rowcount or 0


async def run_retention_loop() -> None:
    while True:
        try:
            n = await purge_old_clicks()
            if n:
                logger.info("Retention: deleted %d old click events", n)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Retention job failed; will retry next cycle")
        await asyncio.sleep(INTERVAL_SECONDS)
