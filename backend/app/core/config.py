"""
Application configuration loaded from environment variables.
Uses pydantic-settings for type-safe, validated configuration.
"""
import logging
import secrets
from functools import lru_cache
from typing import List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    # App
    APP_NAME: str = "URL Shortener"
    APP_ENV: str = Field(default="development")
    DEBUG: bool = Field(default=False)
    BASE_URL: str = Field(default="http://localhost:8000")

    # Database
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/urlshortener"
    )
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30

    # Redis
    REDIS_URL: str = Field(default="redis://localhost:6379/0")
    CACHE_DEFAULT_TTL: int = Field(default=86400)  # 24 hours

    # Rate limiting
    RATE_LIMIT_MAX_REQUESTS: int = Field(default=10)
    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60)

    # Short ID generation
    SHORT_ID_LENGTH: int = 7
    SHORT_ID_MAX_RETRIES: int = 5

    # Auth (optional accounts). Set JWT_SECRET to a long random string in production.
    # Empty = generate a random per-process secret (dev/test only; sessions reset
    # on restart). Outside development a real secret of 32+ chars is mandatory.
    JWT_SECRET: str = Field(default="")
    JWT_EXPIRE_DAYS: int = Field(default=30)
    # Google OAuth client ID (public). Leave empty to disable "Sign in with Google".
    GOOGLE_CLIENT_ID: str = Field(default="")
    # Stricter rate limit for register/login attempts, per IP per window.
    AUTH_RATE_LIMIT_MAX_REQUESTS: int = Field(default=10)

    # Number of trusted reverse proxies in front of the app. The client IP is the
    # Nth entry from the RIGHT of X-Forwarded-For (entries to the left are
    # attacker-controlled). 0 = ignore forwarding headers, use the socket peer.
    TRUSTED_PROXY_COUNT: int = Field(default=1)

    # Abuse controls. Comma-separated hostnames; subdomains are blocked too.
    BLOCKED_DOMAINS: str = Field(default="")

    # Google Safe Browsing API key (optional). When set, destinations flagged as
    # malware / phishing are refused at creation time. Fails open on API errors.
    SAFE_BROWSING_API_KEY: str = Field(default="")

    # Transactional email via Brevo (password reset, email verification).
    # Leave BREVO_API_KEY empty to disable these features.
    BREVO_API_KEY: str = Field(default="")
    EMAIL_FROM: str = Field(default="")  # must be a sender verified in Brevo
    EMAIL_FROM_NAME: str = Field(default="SnapIT")
    # Public frontend origin, used to build the links inside emails.
    FRONTEND_URL: str = Field(default="http://localhost:3000")

    # Distinct reporters needed before a link is blocked automatically.
    REPORT_BLOCK_THRESHOLD: int = Field(default=5)
    REPORT_RATE_LIMIT_MAX_REQUESTS: int = Field(default=5)

    # Delete click events older than this many days (0 = keep forever).
    CLICK_RETENTION_DAYS: int = Field(default=90)

    # CORS — stored as raw comma-separated string; split via the property below.
    # Kept as str (not List[str]) because pydantic-settings tries to json.loads()
    # list-typed env vars before validators run, which breaks `a,b,c` input.
    CORS_ORIGINS: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @model_validator(mode="after")
    def _check_jwt_secret(self) -> "Settings":
        dev = self.APP_ENV.lower() in ("development", "dev", "test", "testing")
        weak = {"dev-insecure-secret-change-me-in-prod-0000", "changeme", "secret"}
        if self.JWT_SECRET in weak:
            raise ValueError("JWT_SECRET is a known default; set a random value (openssl rand -hex 32).")
        if not self.JWT_SECRET:
            if not dev:
                raise ValueError("JWT_SECRET is required (e.g. `openssl rand -hex 32`).")
            self.JWT_SECRET = secrets.token_hex(32)
            logging.getLogger(__name__).warning(
                "JWT_SECRET not set: using a random per-process secret (dev only)."
            )
        elif not dev and len(self.JWT_SECRET) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters.")
        return self

    @property
    def email_enabled(self) -> bool:
        return bool(self.BREVO_API_KEY and self.EMAIL_FROM)

    @property
    def blocked_domains_list(self) -> List[str]:
        return [d.strip().lower().lstrip(".") for d in self.BLOCKED_DOMAINS.split(",") if d.strip()]

    @property
    def cors_origins_list(self) -> List[str]:
        """Split CORS_ORIGINS into a clean list at access time."""
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()


settings = get_settings()
