"""
URL service layer — all business logic for shortening, resolving, and analytics.

Keeping this separate from routes makes it trivially unit-testable and
allows us to swap transports later (CLI, gRPC, worker job) without
touching the core logic.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    AliasTakenError,
    InvalidAliasError,
    InvalidURLError,
    URLDisabledError,
    URLExpiredError,
    URLNotFoundError,
)
from app.core.utils import (
    generate_short_id,
    is_valid_alias,
    is_valid_url,
    normalize_url,
    target_host_problem,
)
from app.models.url import URL
from app.services import safe_browsing
from app.services.cache import CacheClient
from app.models.report import LinkReport

from app.models.click_event import ClickEvent


class URLService:
    def __init__(self, db: AsyncSession, cache: CacheClient):
        self.db = db
        self.cache = cache

    # ----- Creation -----

    async def create_short_url(
        self,
        original_url: str,
        custom_alias: Optional[str] = None,
        expires_in_seconds: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> URL:
        """
        Create a new short URL.

        - Validates URL + alias format up front.
        - Uses DB unique constraint as the source of truth for alias collisions
          (race-safe — two concurrent inserts can't both win).
        - Caches the mapping on create so the first redirect is a cache hit.
        """
        original_url = normalize_url(original_url)
        if not is_valid_url(original_url):
            raise InvalidURLError("Invalid URL. Must be http(s) and well-formed.")
        problem = target_host_problem(
            original_url,
            own_host=urlparse(settings.BASE_URL).hostname or "",
            blocked=settings.blocked_domains_list,
        )
        if problem:
            raise InvalidURLError(problem)
        if await safe_browsing.is_unsafe(original_url):
            raise InvalidURLError("This destination was flagged as unsafe (malware or phishing).")

        if custom_alias is not None:
            if not is_valid_alias(custom_alias):
                raise InvalidAliasError(
                    "Alias must be 3-32 chars, alphanumeric + - _, "
                    "and not a reserved word."
                )
            # Pre-check for nicer error; real enforcement is the unique index.
            existing = await self._find_by_short_id_or_alias(custom_alias)
            if existing is not None:
                raise AliasTakenError(f"Alias '{custom_alias}' is already in use.")

        expires_at: Optional[datetime] = None
        if expires_in_seconds is not None and expires_in_seconds > 0:
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)

        short_id = custom_alias or await self._generate_unique_short_id()

        claim_token = secrets.token_urlsafe(24) if user_id is None else None

        url = URL(
            claim_token_hash=hashlib.sha256(claim_token.encode()).hexdigest() if claim_token else None,
            original_url=original_url,
            short_id=short_id,
            custom_alias=custom_alias,
            expires_at=expires_at,
            user_id=user_id,
        )
        self.db.add(url)
        try:
            await self.db.commit()
        except IntegrityError:
            # Lost the race on alias/short_id uniqueness.
            await self.db.rollback()
            if custom_alias:
                raise AliasTakenError(f"Alias '{custom_alias}' is already in use.")
            # Short_id collision is astronomically rare at 62^7 but possible;
            # just retry once with a fresh one.
            url.short_id = await self._generate_unique_short_id()
            self.db.add(url)
            await self.db.commit()

        await self.db.refresh(url)
        url.claim_token = claim_token  # plain secret, returned once, never stored

        # Warm the cache; TTL aligned with expiration if set.
        ttl = self._cache_ttl_for(url)
        await self.cache.set_url(url.short_id, url.original_url, ttl_seconds=ttl)
        return url

    # ----- Resolution (redirect hot path) -----

    async def resolve(self, short_id: str) -> str:
        """
        Resolve a short_id to its original URL.

        1. Check cache.
        2. On miss, query DB.
        3. Honor expiration.
        4. Populate cache for next time.

        Returns the original_url string. Caller is responsible for the redirect.
        """
        # Step 1: cache.
        cached = await self.cache.get_url(short_id)
        if cached is not None:
            return cached

        # Step 2: DB.
        url = await self._find_by_short_id_or_alias(short_id)
        if url is None:
            # Negative-cache to dampen repeated bogus lookups.
            await self.cache.set_not_found(short_id)
            raise URLNotFoundError(f"Short URL '{short_id}' not found.")

        # Step 3: paused by owner (never cached, so resuming is instant too).
        if url.is_blocked:
            raise URLDisabledError(f"Short URL '{short_id}' was removed after abuse reports.")
        if not url.is_active:
            raise URLDisabledError(f"Short URL '{short_id}' has been disabled.")

        # Step 3b: expiration.
        if url.is_expired():
            raise URLExpiredError(f"Short URL '{short_id}' has expired.")

        # Step 4: repopulate cache.
        ttl = self._cache_ttl_for(url)
        await self.cache.set_url(url.short_id, url.original_url, ttl_seconds=ttl)

        # Race guard: if the owner paused the link between our DB read and the
        # cache write above, the pause's cache delete may have run BEFORE our
        # write and the stale entry would survive for days. Re-check the flag
        # (cache misses only, never the hot path) and undo our write if needed.
        # Ordering argument: pause commits, then deletes. Either our re-read sees
        # the pause (we delete), or it precedes the commit (their delete follows
        # our write).
        flags = (
            await self.db.execute(select(URL.is_active, URL.is_blocked).where(URL.id == url.id))
        ).first()
        if flags is None or not flags[0] or flags[1]:
            await self.cache.delete_url(url.short_id)
            if url.custom_alias and url.custom_alias != url.short_id:
                await self.cache.delete_url(url.custom_alias)
            raise URLDisabledError(f"Short URL '{short_id}' has been disabled.")
        return url.original_url

    # ----- Accounts: history + pause/resume -----

    async def list_user_links(
        self, user_id: int, limit: int = 100, offset: int = 0
    ) -> tuple[list[URL], int]:
        total = (
            await self.db.execute(
                select(func.count()).select_from(URL).where(URL.user_id == user_id)
            )
        ).scalar_one()
        rows = await self.db.execute(
            select(URL)
            .where(URL.user_id == user_id)
            .order_by(URL.created_at.desc(), URL.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows.scalars().all()), total

    async def set_active(self, short_id: str, user_id: int, is_active: bool) -> URL:
        """
        Pause/resume a link. Only the owner may do this; anyone else (or an
        anonymous link) gets "not found" so ownership isn't leaked.
        """
        url = await self._find_by_short_id_or_alias(short_id)
        if url is None or url.user_id != user_id:
            raise URLNotFoundError(f"Short URL '{short_id}' not found.")
        if url.is_blocked:
            raise URLDisabledError("This link was removed after abuse reports and cannot be resumed.")
        url.is_active = is_active
        await self.db.commit()
        # The redirect hot path reads Redis first: drop the entry so a paused
        # link stops working immediately. On resume the next hit re-warms it.
        await self.cache.delete_url(url.short_id)
        if url.custom_alias and url.custom_alias != url.short_id:
            await self.cache.delete_url(url.custom_alias)
        return url

    async def claim_links(self, user_id: int, claims: list[tuple[str, str]]) -> list[str]:
        """
        Attach anonymous links to an account when the caller proves they created
        them (the secret returned at creation). Wrong tokens are skipped silently.
        """
        claimed: list[str] = []
        for short_id, token in claims:
            url = await self._find_by_short_id_or_alias(short_id)
            if url is None or url.user_id is not None or not url.claim_token_hash:
                continue
            digest = hashlib.sha256(token.encode()).hexdigest()
            if hmac.compare_digest(digest, url.claim_token_hash):
                url.user_id = user_id
                url.claim_token_hash = None
                claimed.append(url.short_id)
        if claimed:
            await self.db.commit()
        return claimed

    async def report_link(self, short_id: str, reason: str, details: Optional[str], reporter_hash: str) -> bool:
        """
        File an abuse report. Returns True if this report tipped the link into
        the blocked state. One report per reporter per link.
        """
        url = await self._find_by_short_id_or_alias(short_id)
        if url is None:
            raise URLNotFoundError(f"Short URL '{short_id}' not found.")
        dup = (
            await self.db.execute(
                select(func.count()).select_from(LinkReport).where(
                    LinkReport.short_id == url.short_id, LinkReport.reporter_hash == reporter_hash
                )
            )
        ).scalar_one()
        if dup:
            return False
        self.db.add(LinkReport(short_id=url.short_id, reason=reason, details=details, reporter_hash=reporter_hash))
        await self.db.commit()
        reporters = (
            await self.db.execute(
                select(func.count(func.distinct(LinkReport.reporter_hash))).where(LinkReport.short_id == url.short_id)
            )
        ).scalar_one()
        if reporters >= settings.REPORT_BLOCK_THRESHOLD and not url.is_blocked:
            url.is_blocked = True
            await self.db.commit()
            await self.cache.delete_url(url.short_id)
            if url.custom_alias and url.custom_alias != url.short_id:
                await self.cache.delete_url(url.custom_alias)
            return True
        return False

    async def delete_link(self, short_id: str, user_id: int) -> None:
        """Permanently delete one of your links (and, via cascade, its clicks)."""
        url = await self._find_by_short_id_or_alias(short_id)
        if url is None or url.user_id != user_id:
            raise URLNotFoundError(f"Short URL '{short_id}' not found.")
        sid, alias = url.short_id, url.custom_alias
        await self.db.execute(delete(LinkReport).where(LinkReport.short_id == sid))
        await self.db.execute(delete(ClickEvent).where(ClickEvent.short_id == sid))
        await self.db.delete(url)
        await self.db.commit()
        await self.cache.delete_url(sid)
        if alias and alias != sid:
            await self.cache.delete_url(alias)

    # ----- Analytics -----

    async def record_click(self, short_id: str) -> None:
        """
        Fire-and-forget style analytics write.

        Uses a single atomic UPDATE to avoid read-modify-write races
        when many clicks arrive concurrently.
        """
        stmt = (
            update(URL)
            .where(URL.short_id == short_id)
            .values(
                click_count=URL.click_count + 1,
                last_accessed_at=datetime.now(timezone.utc),
            )
        )
        await self.db.execute(stmt)
        await self.db.commit()

    async def get_analytics(self, short_id: str) -> URL:
        url = await self._find_by_short_id_or_alias(short_id)
        if url is None:
            raise URLNotFoundError(f"Short URL '{short_id}' not found.")
        return url
    
    async def get_click_breakdown(
        self,
        short_id: str,
        dimension,
        limit: int = 10,
    ) -> list[tuple[str, int]]:
        """
        Aggregate click counts grouped by a categorical column.

        `dimension` is a SQLAlchemy column expression (e.g. ClickEvent.device).
        Returns [(label, count), ...] sorted by count descending.
        Rows where the dimension is NULL are excluded.
        """
        stmt = (
            select(dimension, func.count().label("count"))
            .where(ClickEvent.short_id == short_id)
            .where(dimension.is_not(None))
            .group_by(dimension)
            .order_by(func.count().desc())
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return [(label, count) for label, count in result.all()]

    async def get_recent_clicks(
        self, short_id: str, limit: int = 10
    ) -> list[ClickEvent]:
        """Return the N most recent click events for a short_id."""
        stmt = (
            select(ClickEvent)
            .where(ClickEvent.short_id == short_id)
            .order_by(ClickEvent.occurred_at.desc())
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    # ----- Internals -----

    async def _find_by_short_id_or_alias(self, identifier: str) -> Optional[URL]:
        """Lookup by short_id first, then custom_alias (both unique indexes)."""
        stmt = select(URL).where(
            (URL.short_id == identifier) | (URL.custom_alias == identifier)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def _generate_unique_short_id(self) -> str:
        """
        Generate a short_id not present in DB. 62^7 ≈ 3.5T keyspace makes
        the retry loop almost never execute past the first attempt.
        """
        for _ in range(settings.SHORT_ID_MAX_RETRIES):
            candidate = generate_short_id(settings.SHORT_ID_LENGTH)
            existing = await self._find_by_short_id_or_alias(candidate)
            if existing is None:
                return candidate
        # Fall back to a longer ID rather than raising — keeps the service up.
        return generate_short_id(settings.SHORT_ID_LENGTH + 3)

    @staticmethod
    def _cache_ttl_for(url: URL) -> Optional[int]:
        """
        Cache TTL strategy:
        - Links with an expiration: cache for exactly that window. The link
          and its cache entry die together — no stale reads possible.
        - Permanent links: cache for 30 days, auto-renewed on every visit
          (resolve() re-warms on miss) so popular links effectively live
          forever.
        LFU eviction in Upstash is the safety net for memory pressure:
        cold/never-visited entries get pushed out before hot ones.
        """
        PERMANENT_TTL = 30 * 24 * 3600  # 30 days
        if url.expires_at is None:
            return PERMANENT_TTL
        expires_at = url.expires_at
        if expires_at.tzinfo is None:  # SQLite returns naive datetimes; treat as UTC
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        remaining = int((expires_at - datetime.now(timezone.utc)).total_seconds())
        return max(1, remaining)
