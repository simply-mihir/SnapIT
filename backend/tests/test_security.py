"""
Hardening: secrets, client-IP trust, analytics access, link deletion, session
revocation, abusive destinations, the pause/cache race, friendly error pages
and click retention.
"""
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.asyncio


async def _register(client, username="alice", password="correct-horse"):
    r = await client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ----- configuration -----

def test_jwt_secret_rules():
    from app.core.config import Settings

    with pytest.raises(ValueError):  # production needs a secret
        Settings(APP_ENV="production", JWT_SECRET="")
    with pytest.raises(ValueError):  # too short
        Settings(APP_ENV="production", JWT_SECRET="short")
    with pytest.raises(ValueError):  # the old public default is never accepted
        Settings(APP_ENV="development", JWT_SECRET="dev-insecure-secret-change-me-in-prod-0000")
    ok = Settings(APP_ENV="production", JWT_SECRET="x" * 40)
    assert ok.JWT_SECRET == "x" * 40
    dev = Settings(APP_ENV="development", JWT_SECRET="")
    assert len(dev.JWT_SECRET) >= 32  # random per-process, not a public constant


# ----- client IP -----

def _req(headers, peer="9.9.9.9"):
    from starlette.requests import Request

    scope = {
        "type": "http", "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": (peer, 1234), "method": "GET", "path": "/", "query_string": b"",
    }
    return Request(scope)


def test_client_ip_ignores_spoofed_leftmost_entries(monkeypatch):
    from app.core.config import settings
    from app.routes.deps import get_client_ip

    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 1)
    # Attacker sends "1.1.1.1"; the trusted proxy appends the real address.
    assert get_client_ip(_req({"x-forwarded-for": "1.1.1.1, 203.0.113.7"})) == "203.0.113.7"
    assert get_client_ip(_req({})) == "9.9.9.9"
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 0)
    assert get_client_ip(_req({"x-forwarded-for": "1.1.1.1"})) == "9.9.9.9"


async def test_login_throttled_per_account_across_ips(app_client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_MAX_REQUESTS", 3)
    codes = []
    for i in range(6):
        r = await app_client.post(
            "/api/auth/login",
            json={"username": "victim", "password": "guess-number-%d" % i},
            headers={"x-forwarded-for": f"10.0.0.{i}, 198.51.100.{i}"},
        )
        codes.append(r.status_code)
    assert codes[:3] == [401, 401, 401] and 429 in codes[3:]


# ----- analytics access -----

async def test_analytics_owner_only_for_owned_links(app_client):
    owner = await _register(app_client, "owner")
    other = await _register(app_client, "other")
    sid = (await app_client.post("/api/shorten", json={"original_url": "https://example.com/a"}, headers=owner)).json()["short_id"]

    assert (await app_client.get(f"/api/analytics/{sid}", headers=owner)).status_code == 200
    assert (await app_client.get(f"/api/analytics/{sid}", headers=other)).status_code == 404
    assert (await app_client.get(f"/api/analytics/{sid}")).status_code == 404


async def test_anonymous_link_analytics_is_aggregate_only(app_client):
    sid = (await app_client.post("/api/shorten", json={"original_url": "https://example.com/b"})).json()["short_id"]
    body = (await app_client.get(f"/api/analytics/{sid}")).json()
    assert body["recent_clicks"] == [] and body["by_referrer"] == []


# ----- delete + revoke -----

async def test_owner_can_delete_link(app_client):
    owner = await _register(app_client, "owner")
    other = await _register(app_client, "other")
    sid = (await app_client.post("/api/shorten", json={"original_url": "https://example.com/c"}, headers=owner)).json()["short_id"]
    assert (await app_client.get(f"/{sid}", follow_redirects=False)).status_code == 302

    assert (await app_client.delete(f"/api/links/{sid}", headers=other)).status_code == 404
    assert (await app_client.delete(f"/api/links/{sid}")).status_code == 401
    assert (await app_client.delete(f"/api/links/{sid}", headers=owner)).status_code == 204
    assert (await app_client.get(f"/{sid}", follow_redirects=False)).status_code == 404
    assert (await app_client.get("/api/me/links", headers=owner)).json()["total"] == 0


async def test_logout_all_revokes_existing_tokens(app_client):
    h = await _register(app_client, "sam")
    assert (await app_client.get("/api/auth/me", headers=h)).status_code == 200
    assert (await app_client.post("/api/auth/logout-all", headers=h)).status_code == 204
    assert (await app_client.get("/api/auth/me", headers=h)).status_code == 401
    fresh = await app_client.post("/api/auth/login", json={"username": "sam", "password": "correct-horse"})
    assert fresh.status_code == 200
    h2 = {"Authorization": f"Bearer {fresh.json()['access_token']}"}
    assert (await app_client.get("/api/auth/me", headers=h2)).status_code == 200


# ----- abusive destinations -----

@pytest.mark.parametrize("url", [
    "http://localhost/admin", "http://127.0.0.1:8000/x", "http://10.0.0.5/", "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data", "http://testserver/loop", "http://printer.local/",
])
async def test_internal_and_self_targets_rejected(app_client, url):
    r = await app_client.post("/api/shorten", json={"original_url": url})
    assert r.status_code == 400, (url, r.text)


async def test_blocked_domains(app_client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "BLOCKED_DOMAINS", "evil.example")
    assert (await app_client.post("/api/shorten", json={"original_url": "https://evil.example/x"})).status_code == 400
    assert (await app_client.post("/api/shorten", json={"original_url": "https://a.evil.example/x"})).status_code == 400
    assert (await app_client.post("/api/shorten", json={"original_url": "https://notevil.example/x"})).status_code == 201


# ----- pause/cache race -----

async def test_pause_during_cache_fill_does_not_leave_stale_cache(app_client, monkeypatch):
    """Owner pauses after resolve() read the DB but before it wrote the cache."""
    from app.services.cache import cache
    from app.services.url_service import URLService

    h = await _register(app_client, "racer")
    sid = (await app_client.post("/api/shorten", json={"original_url": "https://example.com/r"}, headers=h)).json()["short_id"]
    await cache.delete_url(sid)  # force a cache miss so resolve() goes to the DB

    real_set = cache.set_url

    async def set_then_pause(*a, **k):
        await real_set(*a, **k)  # stale value lands in Redis...
        # ...and the owner's pause (commit + cache delete) already ran earlier:
        r = await app_client.patch(f"/api/links/{sid}", json={"is_active": False}, headers=h)
        assert r.status_code == 200
        await real_set(*a, **k)  # simulate our write landing AFTER their delete

    monkeypatch.setattr(cache, "set_url", set_then_pause)
    first = await app_client.get(f"/{sid}", follow_redirects=False)
    monkeypatch.setattr(cache, "set_url", real_set)
    assert first.status_code in (302, 403)
    assert (await app_client.get(f"/{sid}", follow_redirects=False)).status_code == 403


# ----- friendly error pages -----

async def test_browsers_get_html_error_pages_api_clients_get_json(app_client):
    html = await app_client.get("/nope123", headers={"accept": "text/html,application/xhtml+xml"})
    assert html.status_code == 404 and "text/html" in html.headers["content-type"] and "Link not found" in html.text
    js = await app_client.get("/nope123")
    assert js.status_code == 404 and js.json()["detail"]


# ----- retention -----

async def test_old_click_events_are_purged(app_client, monkeypatch):
    from sqlalchemy import select, func
    from app.core.config import settings
    from app.db import database as db_mod
    from app.models.click_event import ClickEvent
    from app.services.retention import purge_old_clicks

    sid = (await app_client.post("/api/shorten", json={"original_url": "https://example.com/p"})).json()["short_id"]
    now = datetime.now(timezone.utc)
    async with db_mod.AsyncSessionLocal() as s:
        s.add_all([
            ClickEvent(short_id=sid, occurred_at=now - timedelta(days=200)),
            ClickEvent(short_id=sid, occurred_at=now - timedelta(days=1)),
        ])
        await s.commit()
    monkeypatch.setattr(settings, "CLICK_RETENTION_DAYS", 90)
    assert await purge_old_clicks() == 1
    async with db_mod.AsyncSessionLocal() as s:
        assert (await s.execute(select(func.count()).select_from(ClickEvent))).scalar_one() == 1


# ----- claiming anonymous links -----

async def test_claim_anonymous_link_with_token(app_client):
    anon = await app_client.post("/api/shorten", json={"original_url": "https://example.com/claim"})
    body = anon.json()
    assert body["claim_token"]
    h = await _register(app_client, "claimer")
    other = await _register(app_client, "other")

    bad = await app_client.post("/api/links/claim", json={"claims": [{"short_id": body["short_id"], "token": "wrong"}]}, headers=h)
    assert bad.json() == {"claimed": []}
    assert (await app_client.post("/api/links/claim", json={"claims": []})).status_code == 401

    ok = await app_client.post("/api/links/claim", json={"claims": [{"short_id": body["short_id"], "token": body["claim_token"]}]}, headers=h)
    assert ok.json() == {"claimed": [body["short_id"]]}
    assert (await app_client.get("/api/me/links", headers=h)).json()["total"] == 1
    # The token is single-use: nobody else can claim it afterwards.
    again = await app_client.post("/api/links/claim", json={"claims": [{"short_id": body["short_id"], "token": body["claim_token"]}]}, headers=other)
    assert again.json() == {"claimed": []}


async def test_signed_in_links_have_no_claim_token(app_client):
    h = await _register(app_client, "owner2")
    r = await app_client.post("/api/shorten", json={"original_url": "https://example.com/o"}, headers=h)
    assert r.json()["claim_token"] is None


# ----- safe browsing -----

async def test_unsafe_destination_rejected_and_fails_open(app_client, monkeypatch):
    from app.core.config import settings
    from app.services import safe_browsing

    monkeypatch.setattr(settings, "SAFE_BROWSING_API_KEY", "k")

    class Resp:
        def __init__(self, code, data): self.status_code, self._d = code, data
        def json(self): return self._d

    def client_factory(resp=None, boom=False):
        class C:
            def __init__(self, *a, **k): ...
            async def __aenter__(self): return self
            async def __aexit__(self, *a): ...
            async def post(self, *a, **k):
                if boom: raise RuntimeError("down")
                return resp
        return C

    monkeypatch.setattr(safe_browsing.httpx, "AsyncClient", client_factory(Resp(200, {"matches": [{"threatType": "MALWARE"}]})))
    assert (await app_client.post("/api/shorten", json={"original_url": "https://bad.example/x"})).status_code == 400
    monkeypatch.setattr(safe_browsing.httpx, "AsyncClient", client_factory(Resp(200, {})))
    assert (await app_client.post("/api/shorten", json={"original_url": "https://good.example/x"})).status_code == 201
    monkeypatch.setattr(safe_browsing.httpx, "AsyncClient", client_factory(boom=True))
    assert (await app_client.post("/api/shorten", json={"original_url": "https://ok.example/y"})).status_code == 201


# ----- abuse reports -----

async def test_reports_block_link_after_threshold(app_client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "REPORT_BLOCK_THRESHOLD", 3)
    owner = await _register(app_client, "owner3")
    sid = (await app_client.post("/api/shorten", json={"original_url": "https://example.com/rep"}, headers=owner)).json()["short_id"]
    assert (await app_client.get(f"/{sid}", follow_redirects=False)).status_code == 302  # also warms cache

    def rep(ip):
        return app_client.post("/api/report", json={"short_id": sid, "reason": "phishing"}, headers={"x-forwarded-for": f"x, {ip}"})

    assert (await rep("1.1.1.1")).status_code == 202
    assert (await rep("1.1.1.1")).status_code == 202  # same reporter counts once
    assert (await app_client.get(f"/{sid}", follow_redirects=False)).status_code == 302
    await rep("2.2.2.2")
    await rep("3.3.3.3")
    assert (await app_client.get(f"/{sid}", follow_redirects=False)).status_code == 403

    r = await app_client.patch(f"/api/links/{sid}", json={"is_active": True}, headers=owner)
    assert r.status_code == 403  # owner can't resume a blocked link
    items = (await app_client.get("/api/me/links", headers=owner)).json()["items"]
    assert items[0]["is_blocked"] is True


async def test_report_unknown_link_and_validation(app_client):
    assert (await app_client.post("/api/report", json={"short_id": "nope", "reason": "spam"})).status_code == 404
    assert (await app_client.post("/api/report", json={"short_id": "nope", "reason": "bogus"})).status_code == 422


# ----- email verification + password reset -----

@pytest.fixture
def mailbox(monkeypatch):
    """Turn email on and capture outgoing mail instead of calling Brevo."""
    from app.core.config import settings
    from app.services import email_service

    sent = []
    monkeypatch.setattr(settings, "BREVO_API_KEY", "k")
    monkeypatch.setattr(settings, "EMAIL_FROM", "noreply@example.test")
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://app.test")

    class Resp:
        status_code = 201
        text = ""

    class Client:
        def __init__(self, *a, **k): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): ...
        async def post(self, url, json=None, headers=None):
            sent.append({"to": json["to"][0]["email"], "subject": json["subject"], "text": json["textContent"], "key": headers["api-key"]})
            return Resp()

    monkeypatch.setattr(email_service.httpx, "AsyncClient", Client)
    return sent


def _token_from(mail):
    import re
    return re.search(r"token=([\w\-\.]+)", mail["text"]).group(1)


async def test_email_disabled_by_default(app_client):
    h = await _register(app_client, "noemail")
    assert (await app_client.get("/api/auth/config")).json()["email_enabled"] is False
    assert (await app_client.post("/api/auth/email", json={"email": "a@b.co"}, headers=h)).status_code == 503
    r = await app_client.post("/api/auth/forgot-password", json={"email": "a@b.co"})
    assert r.status_code == 202  # same answer; nothing is sent


async def test_verify_email_then_reset_password_flow(app_client, mailbox):
    h = await _register(app_client, "resetter", "old-password-1")
    assert (await app_client.get("/api/auth/me", headers=h)).json()["email"] is None

    # Add an email: nothing is stored until the link is clicked.
    assert (await app_client.post("/api/auth/email", json={"email": "Me@Example.com"}, headers=h)).status_code == 202
    assert mailbox[-1]["to"] == "me@example.com" and "/verify?token=" in mailbox[-1]["text"]
    assert (await app_client.get("/api/auth/me", headers=h)).json()["email"] is None
    v = await app_client.post("/api/auth/verify-email", json={"token": _token_from(mailbox[-1])})
    assert v.status_code == 200 and v.json()["email"] == "me@example.com"

    # Forgot password: mail goes out for a known address, with a single-use link.
    assert (await app_client.post("/api/auth/forgot-password", json={"email": "me@example.com"})).status_code == 202
    reset_mail = mailbox[-1]
    assert reset_mail["subject"].startswith("Reset") and "/reset?token=" in reset_mail["text"]
    token = _token_from(reset_mail)

    ok = await app_client.post("/api/auth/reset-password", json={"token": token, "password": "brand-new-pass-2"})
    assert ok.status_code == 200
    # Old password dead, new one works, old session revoked, link can't be reused.
    assert (await app_client.post("/api/auth/login", json={"username": "resetter", "password": "old-password-1"})).status_code == 401
    assert (await app_client.post("/api/auth/login", json={"username": "resetter", "password": "brand-new-pass-2"})).status_code == 200
    assert (await app_client.get("/api/auth/me", headers=h)).status_code == 401
    again = await app_client.post("/api/auth/reset-password", json={"token": token, "password": "another-pass-3"})
    assert again.status_code == 400


async def test_forgot_password_does_not_reveal_accounts(app_client, mailbox):
    known = await app_client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"})
    assert known.status_code == 202 and mailbox == []
    h = await _register(app_client, "real")
    await app_client.post("/api/auth/email", json={"email": "real@example.com"}, headers=h)
    await app_client.post("/api/auth/verify-email", json={"token": _token_from(mailbox[-1])})
    mailbox.clear()
    hit = await app_client.post("/api/auth/forgot-password", json={"email": "real@example.com"})
    assert hit.status_code == 202 and hit.json() == known.json() and len(mailbox) == 1


async def test_email_tokens_cannot_be_used_as_sessions_or_swapped(app_client, mailbox):
    from app.core.security import create_email_token

    h = await _register(app_client, "tok")
    uid = (await app_client.get("/api/auth/me", headers=h)).json()["id"]
    forged = create_email_token("reset", uid, minutes=5, pw="x")
    assert (await app_client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"})).status_code == 401
    # A verify token is not accepted as a reset token and vice versa.
    verify_tok = create_email_token("verify", uid, minutes=5, email="x@y.co")
    assert (await app_client.post("/api/auth/reset-password", json={"token": verify_tok, "password": "whatever-123"})).status_code == 400
    assert (await app_client.post("/api/auth/verify-email", json={"token": forged})).status_code == 400
    expired = create_email_token("reset", uid, minutes=-5, pw="x")
    assert (await app_client.post("/api/auth/reset-password", json={"token": expired, "password": "whatever-123"})).status_code == 400


async def test_cannot_claim_an_email_owned_by_another_account(app_client, mailbox):
    a = await _register(app_client, "first")
    await app_client.post("/api/auth/email", json={"email": "shared@example.com"}, headers=a)
    await app_client.post("/api/auth/verify-email", json={"token": _token_from(mailbox[-1])})
    b = await _register(app_client, "second")
    r = await app_client.post("/api/auth/email", json={"email": "shared@example.com"}, headers=b)
    assert r.status_code == 409


async def test_register_with_email_sends_confirmation_but_stores_nothing(app_client, mailbox):
    r = await app_client.post("/api/auth/register", json={"username": "withmail", "password": "long-enough-pw", "email": "new@example.com"})
    assert r.status_code == 201 and r.json()["user"]["email"] is None
    assert mailbox[-1]["to"] == "new@example.com"
    bad = await app_client.post("/api/auth/register", json={"username": "badmail", "password": "long-enough-pw", "email": "not-an-email"})
    assert bad.status_code == 422


async def test_mail_rate_limited_per_address(app_client, mailbox):
    h = await _register(app_client, "spammer")
    codes = [(await app_client.post("/api/auth/email", json={"email": "victim@example.com"}, headers=h)).status_code for _ in range(5)]
    assert codes[:3] == [202, 202, 202] and codes[3] == 429


# ----- Brevo keep-alive -----

async def test_keepalive_pings_brevo_readonly(monkeypatch):
    from app.core.config import settings
    from app.services import email_keepalive

    calls = []

    class Resp:
        def __init__(self, code): self.status_code = code

    class Client:
        code = 200
        def __init__(self, *a, **k): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): ...
        async def get(self, url, params=None, headers=None):
            calls.append((url, params, headers["api-key"]))
            return Resp(Client.code)

    monkeypatch.setattr(email_keepalive.httpx, "AsyncClient", Client)

    # Email not configured -> no network call at all.
    monkeypatch.setattr(settings, "BREVO_API_KEY", "")
    assert await email_keepalive.ping_brevo() is False and calls == []

    monkeypatch.setattr(settings, "BREVO_API_KEY", "k-123")
    monkeypatch.setattr(settings, "EMAIL_FROM", "noreply@example.test")
    assert await email_keepalive.ping_brevo() is True
    assert calls == [("https://api.brevo.com/v3/smtp/blockedContacts", {"limit": 1}, "k-123")]

    Client.code = 401  # revoked key: reported, never raised
    assert await email_keepalive.ping_brevo() is False
