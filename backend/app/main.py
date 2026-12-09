"""
FastAPI application entrypoint.

Wiring:
- Lifespan context manages Redis + DB connections.
- CORS configured for the frontend.
- Three routers: api/shorten+analytics, health, and the redirect catch-all
  (mounted last so /api and /health take precedence).
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.db.database import init_db
from app.routes import auth, health, redirect, shorten
from app.services.cache import cache
from app.observability import setup_observability
from app.db.database import engine
from app.services.event_consumer import consumer as event_consumer
from app.services.email_keepalive import run_keepalive_loop
from app.services.retention import run_retention_loop

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start/stop Redis + DB + event consumer; create tables on first boot."""
    logger.info("Starting %s (env=%s)", settings.APP_NAME, settings.APP_ENV)
    await cache.connect()
    await init_db()
    await event_consumer.start()
    retention_task = asyncio.create_task(run_retention_loop())
    keepalive_task = asyncio.create_task(run_keepalive_loop())
    logger.info("Startup complete.")
    try:
        yield
    finally:
        logger.info("Shutting down...")
        retention_task.cancel()
        keepalive_task.cancel()
        await event_consumer.stop()
        await cache.disconnect()


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Scalable URL shortener with Redis caching, rate limiting, and analytics.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Wire up observability (no-op locally if OTEL env vars are not set).
setup_observability(app, engine)

# Order matters: API + health first, redirect catch-all last.
app.include_router(shorten.router)
app.include_router(auth.router)
app.include_router(health.router)
app.include_router(redirect.router)


@app.get("/", include_in_schema=False)
async def root() -> dict:
    return {
        "service": settings.APP_NAME,
        "version": "1.0.0",
        "docs": "/docs",
    }
