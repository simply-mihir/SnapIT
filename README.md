<div align="center">
  <h1> SnapIT — URL Shortener</h1>
  <p>
    <b>A production-grade, event-driven URL shortener with sub-50ms redirects, distributed tracing, and per-link device analytics.</b>
  </p>
  <p>
    <a href="https://snapit-url-shortener.netlify.app">
      <img src="https://img.shields.io/badge/Live_Demo-Netlify-00C7B7?style=for-the-badge&logo=netlify&logoColor=white" alt="Live Demo">
    </a>
    <a href="https://github.com/simply-mihir/SnapIT/actions/workflows/deploy.yml">
      <img src="https://github.com/simply-mihir/SnapIT/actions/workflows/deploy.yml/badge.svg" alt="CI & Deploy">
    </a>
    <a href="https://github.com/simply-mihir/SnapIT/releases">
      <img src="https://img.shields.io/badge/Latest_Release-v1.5.1-2ea44f?style=for-the-badge&logo=github&logoColor=white" alt="Latest Release">
    </a>
    <a href="LICENSE">
      <img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License">
    </a>
  </p>

  <p>
    <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=FastAPI&logoColor=white" alt="FastAPI">
    <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
    <img src="https://img.shields.io/badge/Next.js-14-000000?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js">
    <img src="https://img.shields.io/badge/PostgreSQL-316192?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL">
    <img src="https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white" alt="Redis">
    <img src="https://img.shields.io/badge/OpenTelemetry-425CC7?style=flat-square&logo=opentelemetry&logoColor=white" alt="OpenTelemetry">
    <img src="https://img.shields.io/badge/Grafana-F46800?style=flat-square&logo=grafana&logoColor=white" alt="Grafana">
    <img src="https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker">
    <img src="https://img.shields.io/badge/Tailwind-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind">
  </p>

  <img src="docs/demo.gif" alt="SnapIT demo: shorten a link, sign in, view history, pause and resume a link" width="860" />
  <br />
  <sub><b>Demo:</b> shorten anonymously → optionally sign in → find your links later → pause &amp; resume them. (Recorded on a local dev instance.)</sub>
</div>

---

**SnapIT** is a low-latency URL shortener built around three architectural pillars:

1.  **Redis cache-aside** for sub-50ms hot-path redirects
2.  **Redis Streams** for non-blocking, at-least-once click analytics with crash recovery
3.  **OpenTelemetry → Grafana Cloud** for production-grade observability with traces and metrics

The service runs entirely on free-tier infrastructure (Render + Supabase + Upstash + Netlify + Grafana Cloud + cron-job.org, deployed through GitHub Actions), serves ~20 DAU, and surfaces a live Grafana dashboard with latency percentiles, error rate, cache hit ratio, CPU, memory, and Python GC activity.

Accounts are an **optional add-on**: anyone can shorten a link with no sign-up, but people who want to find their links again can sign in with Google or a username + password, see a history of everything they created, and **pause / resume** any link.

---

## Table of Contents

1. [Key Features](#1-key-features)
   - 1.1 [Screenshots](#11-screenshots)
2. [System Architecture](#2-system-architecture)
3. [Flow Diagrams](#3-flow-diagrams)
   - 3.1 [Redirect Hot Path](#31-redirect-hot-path)
   - 3.2 [Event-Driven Analytics Pipeline](#32-event-driven-analytics-pipeline)
   - 3.3 [Shorten Logic Flowchart](#33-shorten-logic-flowchart)
   - 3.4 [Accounts, History & Pause/Resume](#34-accounts-history--pauseresume)
4. [API Reference](#4-api-reference)
5. [Database Schema](#5-database-schema)
6. [Quick Start — Local Development](#6-quick-start--local-development)
7. [Running Tests](#7-running-tests)
8. [Project Structure](#8-project-structure)
9. [Environment Configuration](#9-environment-configuration)
10. [Free-Tier Deployment Guide](#10-free-tier-deployment-guide)
11. [Observability](#11-observability)
12. [Analytics Pipeline](#12-analytics-pipeline)
13. [Production Notes](#13-production-notes)
14. [Design Documents](#14-design-documents)
15. [License](#15-license)

---

## 1. Key Features

### Core capabilities
-  **Sub-50ms redirects** — Redis cache-aside with negative caching for unknown short IDs
-  **Custom aliases** — race-safe uniqueness enforced by Postgres unique index, with reserved-keyword filtering
-  **Flexible expiration** — TTL specified in minutes, hours, or days; expired links return `410 Gone`
-  **Per-IP rate limiting** — Redis fixed-window counters with `Retry-After` headers (the client IP is read from the right of `X-Forwarded-For` via `TRUSTED_PROXY_COUNT`, so it can't be spoofed; register / login are also throttled per account)
-  **URL validation** — `http`/`https` only, malformed URLs rejected at the schema layer
-  **QR code generation** — every short URL renders an inline QR, downloadable as PNG
-  **Optional accounts** — sign in with Google or username + password; anonymous shortening is unchanged and never requires a sign-up
-  **Link history** — every link created while signed in, with status (Active / Paused / Expired), click count and expiry, search, and delete, so a lost short link can always be found again
-  **Pause / resume** — owners can disable a link instantly (visitors get `403`, even if it was cached) and re-enable it later
-  **Light & dark theme** — custom Tailwind palette with serif headings and glassmorphic UI

### Engineering depth
-  **Event-driven analytics** — Redis Streams + background consumer with at-least-once delivery
-  **Distributed tracing** — OpenTelemetry instrumentation across FastAPI → SQLAlchemy → asyncpg → Redis
-  **Production metrics** — Grafana Cloud dashboard with P50/P95/P99 latency, error rate, CPU, memory, GC activity
-  **Dashboard-as-code** — Grafana JSON committed to repo at [`docs/grafana/service-health.json`](docs/grafana/service-health.json)
-  **Postgres Row-Level Security** — locks down Supabase's auto-generated public REST API (enabled automatically on `users`, `urls` and `click_events` at startup)
-  **Claim your old links** — links created anonymously stay claimable: the browser keeps a per-link secret and attaches them to your account when you sign in (only a hash is stored server-side)
-  **Abuse controls** — optional Google Safe Browsing check at creation, internal / self-referencing targets refused, domain blocklist, and a public report form that switches a link off automatically after several distinct reporters
-  **Email verification & password reset** — optional, via Brevo's free tier. Links are single-purpose signed tokens: confirmation lasts 24 h, a reset link lasts 1 h and works once (it dies as soon as the password changes), and resetting signs out every device
-  **Account security** — scrypt password hashing, signed JWT sessions, Google ID-token verification (audience / issuer / verified-email checks), no username enumeration on login
-  **CI/CD** — GitHub Actions runs tests + build, redeploys Render, and waits until the live backend reports the pushed commit; Netlify builds the frontend only when `frontend/` changes (see [Netlify credits](#netlify-credits))
-  **Stateless backend** — horizontally scalable, all state in Postgres + Redis
-  **Containerized** — `docker compose up` for zero-friction local development
-  **Offline test suite** — 55 pytest-asyncio tests with SQLite + fakeredis, no external services needed

### 1.1 Screenshots

<table>
  <tr>
    <td align="center"><img src="docs/screenshots/home-dark.png" alt="Home page (dark, signed in)" /><br /><sub><b>Home</b> — dark theme, signed in</sub></td>
    <td align="center"><img src="docs/screenshots/home-light.png" alt="Home page (light, anonymous)" /><br /><sub><b>Home</b> — light theme, anonymous</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/login-dark.png" alt="Sign in page" /><br /><sub><b>Sign in</b> — username &amp; password or Google, with “Forgot your password?”</sub></td>
    <td align="center"><img src="docs/screenshots/history-dark.png" alt="Link history (dark)" /><br /><sub><b>Link history</b> — search, status, clicks, pause / resume / delete</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/history-light.png" alt="Link history (light)" /><br /><sub><b>Link history</b> — light theme (a paused link is dimmed with a Resume button)</sub></td>
    <td align="center"><img src="docs/screenshots/account-light.png" alt="Account settings (light)" /><br /><sub><b>Account</b> — add and confirm an email address</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/forgot-dark.png" alt="Forgot password page (dark)" /><br /><sub><b>Forgot password</b> — request a reset link by email</sub></td>
    <td align="center"><img src="docs/screenshots/reset-light.png" alt="Reset password page (light)" /><br /><sub><b>Reset password</b> — choose a new password from the emailed link</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="docs/screenshots/report-dark.png" alt="Report a link page (dark)" /><br /><sub><b>Report a link</b> — flag abusive links; several reports switch one off</sub></td>
  </tr>
</table>

> Screenshots were captured against a local dev instance, which is why short links show `localhost` (email was stubbed, nothing was sent).

---

## 2. System Architecture

```mermaid
graph TB
    subgraph Client[" Client Layer"]
        Browser["Browser<br/>(Next.js + Tailwind)"]
    end

    subgraph Edge[" Edge Layer"]
        Netlify["Netlify CDN<br/>(static frontend)"]
        Render["Render Web Service<br/>(FastAPI + Uvicorn)"]
    end

    subgraph Data[" Data Layer"]
        Postgres[("Supabase Postgres<br/>urls · users · click_events<br/>RLS enabled")]
        Redis[("Upstash Redis<br/>cache · streams · rate-limiter")]
    end

    subgraph Observability[" Observability"]
        Grafana["Grafana Cloud<br/>OTLP/HTTP gateway"]
    end

    subgraph Automation[" Keep-alive"]
        Cron["cron-job.org<br/>health ping + Supabase keep-alive"]
        PgCron["Supabase pg_cron<br/>3-day backend wake-up<br/>(keeps the Brevo key active)"]
        WeeklyGH["GitHub Actions<br/>weekly wake-up"]
    end

    subgraph CI[" CI/CD"]
        GH["GitHub Actions<br/>test · build · deploy"]
        Repo["GitHub repo<br/>(push to main)"]
    end

    subgraph Ext[" External (optional)"]
        Google["Google Identity<br/>sign-in"]
        Brevo["Brevo<br/>reset + confirmation email"]
        SafeB["Google Safe Browsing<br/>link check"]
    end

    Browser -- "HTTPS" --> Netlify
    Browser -- "/api/* + /{short_id}" --> Render
    Netlify -. "static assets" .-> Browser

    Render -- "cache-aside" --> Redis
    Render -- "shorten + analytics queries" --> Postgres
    Render -- "XADD click events" --> Redis
    Render -. "XREADGROUP<br/>(in-process consumer)" .-> Redis
    Render -- "bulk INSERT click_events" --> Postgres

    Render -. "OTLP traces + metrics" .-> Grafana

    Cron -- "GET /health/ready" --> Render
    Cron -- "REST ping every 12h<br/>(prevents auto-pause)" --> Postgres
    PgCron -- "GET /health/ready<br/>every 3 days" --> Render
    WeeklyGH -- "GET /health/ready<br/>weekly" --> Render
    Render -. "send mail + daily<br/>key keep-alive call" .-> Brevo
    Render -. "URL check on create" .-> SafeB

    GH -- "deploy hook" --> Render
    Repo -- "Git push (frontend/ only)" --> Netlify

    Browser -. "ID token" .-> Google
    Render -. "verify ID token" .-> Google

    classDef client fill:#dbeafe,stroke:#3b82f6,stroke-width:2px,color:#0a0a0a
    classDef edge fill:#fef3c7,stroke:#f59e0b,stroke-width:2px,color:#0a0a0a
    classDef data fill:#dcfce7,stroke:#22c55e,stroke-width:2px,color:#0a0a0a
    classDef obs fill:#fce7f3,stroke:#ec4899,stroke-width:2px,color:#0a0a0a
    classDef auto fill:#e0e7ff,stroke:#6366f1,stroke-width:2px,color:#0a0a0a
    classDef ext fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#0a0a0a
    class Browser client
    class Netlify,Render edge
    class Postgres,Redis data
    class Grafana obs
    class Cron,PgCron,WeeklyGH,GH auto
    class Google,Brevo,SafeB ext
```

Each layer has a single, well-defined responsibility. The backend is stateless — all session and analytics state lives in Postgres + Redis — so it scales horizontally without code changes.

---

## 3. Flow Diagrams

### 3.1 Redirect Hot Path

The latency-critical path. Optimized for cache hits — DB is touched only on miss.

```mermaid
sequenceDiagram
    autonumber
    actor User as Browser
    participant API as FastAPI<br/>Redirect Handler
    participant Cache as Redis Cache
    participant DB as PostgreSQL
    participant Stream as Redis Stream

    User->>+API: GET /abc123
    API->>+Cache: GET url:abc123

    alt  Cache Hit (90%+ of requests)
        Cache-->>-API: original_url
        API-->>User: 302 Found  (P50 ~30ms)
    else  Cache Miss
        Cache-->>API: nil
        API->>+DB: SELECT urls WHERE short_id='abc123'
        DB-->>-API: row
        alt URL not found
            API->>Cache: SET negative cache (30s TTL)
            API-->>User: 404 Not Found
        else URL paused by owner
            API-->>User: 403 Forbidden (never cached)
        else URL expired
            API-->>User: 410 Gone
        else URL valid
            API->>Cache: SET url:abc123 (TTL aligned with expiry)
            API-->>-User: 302 Found
        end
    end

    Note over API,Stream: BackgroundTasks (fire-and-forget)
    API->>Stream: XADD short_id, ts, ua, referrer
```

**Why this is fast:**
- Cache hit path is one Redis `GET` plus a 302 response — no DB roundtrip, no JSON serialization.
- Cache write happens before the response is sent on miss, so the second request is always a hit.
- Negative caching (`__NOT_FOUND__` sentinel with 30s TTL) prevents repeated DB hits for bogus IDs.
- Analytics writes are deferred to a background task — they never block the response.
- Pausing a link deletes its Redis entry and paused links are never cached, so the `403` takes effect immediately without adding any cost to the hot path.

### 3.2 Event-Driven Analytics Pipeline

Click events are recorded asynchronously with at-least-once delivery semantics via Redis consumer groups.

```mermaid
sequenceDiagram
    autonumber
    actor User as Browser
    participant Producer as Producer<br/>(redirect handler)
    participant Stream as Redis Stream<br/>"snapit:clicks"<br/>MAXLEN ~ 100k
    participant Consumer as Consumer<br/>(asyncio task)
    participant Parser as user-agents<br/>parser
    participant DB as Postgres<br/>(click_events + urls)

    User->>Producer: short URL click
    Producer->>Stream: XADD short_id, ts, ua, referrer
    Note right of Producer: Returns immediately<br/>(non-blocking)

    loop every ~45 s (BLOCK_MS = 45000)
        Consumer->>Stream: XREADGROUP snapit-consumers
        alt  Events available
            Stream-->>Consumer: up to 100 events
            Consumer->>Parser: parse User-Agent strings
            Parser-->>Consumer: device · browser · OS
            Consumer->>+DB: bulk INSERT click_events
            Consumer->>DB: UPDATE urls.click_count + last_accessed_at
            DB-->>-Consumer: commit 
            Consumer->>Stream: XACK msg_ids
        else  Stream empty
            Stream-->>Consumer: nil
            Note right of Consumer: re-block, no DB write
        end
    end
```

**Guarantees:**
- **At-least-once delivery** — events stay in the Pending Entries List until XACK'd; consumer crashes redeliver, not lose.
- **Idempotent processing** — duplicate events would create duplicate `click_events` rows, but `click_count` aggregates remain correct because they're computed by the consumer as deltas, not absolute values.
- **Crash recovery** — if the consumer dies mid-batch, the next consumer (or restarted same one) picks up the unacknowledged batch via `XREADGROUP`.
- **Horizontal scaling** — adding a second consumer to the same group automatically load-balances new messages between consumers, no code changes.

### 3.3 Shorten Logic Flowchart

Decision tree for `POST /api/shorten`.

```mermaid
flowchart TD
    Start([ POST /api/shorten]) --> RateLimit{Per-IP rate<br/>limit exceeded?}

    RateLimit -- yes --> Err429[ 429 Too Many Requests<br/>Retry-After: N]
    RateLimit -- no --> ValidateURL{URL valid?<br/>http/https only}

    ValidateURL -- no --> Err400a[ 400 Invalid URL]
    ValidateURL -- yes --> HasAlias{custom_alias<br/>provided?}

    HasAlias -- yes --> ValidateAlias{Alias format ok?<br/>3-32 chars<br/>alphanumeric + - _<br/>not reserved}
    HasAlias -- no --> GenID[ Generate random Base62<br/>7-char ID<br/>via secrets.choice]

    ValidateAlias -- no --> Err400b[ 400 Invalid Alias]
    ValidateAlias -- yes --> CheckAlias{Alias exists<br/>in DB?}

    CheckAlias -- yes --> Err409[ 409 Alias Taken]
    CheckAlias -- no --> ComputeTTL
    GenID --> ComputeTTL

    ComputeTTL[ Compute expires_at<br/>from value + unit] --> Insert[( INSERT INTO urls)]

    Insert -- IntegrityError --> Retry{retry once<br/>with fresh ID}
    Retry -- ok --> CacheSet
    Retry -- fail --> Err500[ 500 Server Error]

    Insert -- success --> CacheSet[( SET cache<br/>TTL aligned with expiry)]
    CacheSet --> Resp201[ 201 Created<br/>+ short_url<br/>+ QR-renderable URL]

    classDef errNode fill:#fee2e2,stroke:#ef4444,color:#0a0a0a
    classDef okNode fill:#dcfce7,stroke:#22c55e,color:#0a0a0a
    classDef decisionNode fill:#fef3c7,stroke:#f59e0b,color:#0a0a0a
    class Err429,Err400a,Err400b,Err409,Err500 errNode
    class Resp201 okNode
    class RateLimit,ValidateURL,HasAlias,ValidateAlias,CheckAlias,Retry decisionNode
```

### 3.4 Accounts, History & Pause/Resume

Accounts are optional: `POST /api/shorten` works with or without a token. When a valid bearer token is sent, the link is attached to that user (`urls.user_id`); anonymous links stay ownerless.

```mermaid
sequenceDiagram
    autonumber
    actor U as Browser
    participant API as FastAPI
    participant G as Google (optional)
    participant DB as PostgreSQL
    participant C as Redis Cache

    alt Username + password
        U->>API: POST /api/auth/register or /login
        API->>DB: INSERT or SELECT users (scrypt hash)
    else Google
        U->>G: Sign in with Google (Identity Services)
        G-->>U: ID token
        U->>API: POST /api/auth/google
        API->>G: Verify token (audience, issuer, verified email)
        API->>DB: Find or create user
    end
    API-->>U: JWT (30 days)

    U->>API: POST /api/shorten + Bearer JWT
    API->>DB: INSERT urls with user_id
    U->>API: GET /api/me/links
    API->>DB: SELECT urls WHERE user_id
    DB-->>U: History (status, clicks, expiry)

    U->>API: PATCH /api/links/id  is_active=false
    API->>DB: UPDATE urls SET is_active = false
    API->>C: DEL url:id
    Note over U,C: Next visit: cache miss, DB says paused, 403 returned and nothing is cached
```

**Design decisions** (full rationale in [`docs/design/accounts-and-history.md`](docs/design/accounts-and-history.md)):

| Topic | Decision |
| :--- | :--- |
| Sessions | Signed JWT (HS256, 30 days) sent as `Authorization: Bearer`. Frontend and API are on different origins, which avoids cross-site cookie issues |
| Passwords | stdlib `scrypt` with a per-user salt; no native dependencies on the free tier |
| Google sign-in | Identity Services button → ID token → backend verifies audience, issuer and verified email. No client secret, no redirect flow |
| Pausing | `urls.is_active` flag; redirect returns `403` (distinct from `410` expired). Only the owner can toggle it; other users get `404` |
| Cache safety | Pause / resume deletes the Redis entry and `resolve()` never caches a paused link |
| Schema changes | Idempotent `ADD COLUMN IF NOT EXISTS` at startup, so existing databases upgrade themselves |

---

## 4. API Reference

| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/shorten` | Create a short URL (optionally with custom alias + expiration). Anonymous; attaches to your history if a bearer token is sent |
| `GET`  | `/api/analytics/{short_id}` | Analytics: clicks, device/browser/OS breakdown, referrers, recent events. Owner-only for links created while signed in; anonymous links expose aggregate counts only |
| `GET`  | `/{short_id}` | 302 Redirect to original (404 if missing, 403 if paused by its owner, 410 if expired) |
| `POST` | `/api/auth/register` | *Optional accounts.* Create a username + password account → JWT |
| `POST` | `/api/auth/login` | Sign in with username + password → JWT |
| `POST` | `/api/auth/email` | Start confirming an email address for the signed-in account (sends a link; only stored once confirmed) |
| `POST` | `/api/auth/verify-email` | Confirm an address with the emailed token |
| `POST` | `/api/auth/forgot-password` | Email a reset link. Always answers `202`, so it can't be used to find registered addresses |
| `POST` | `/api/auth/reset-password` | Set a new password with the emailed token (single-use, 1 hour). Signs out all sessions |
| `POST` | `/api/auth/google` | Sign in with a Google ID token → JWT (enabled when `GOOGLE_CLIENT_ID` is set) |
| `GET`  | `/api/auth/config` | Public sign-in config (Google client ID, or `null`), used by the frontend to show the Google button |
| `GET`  | `/api/auth/me` | Current user (requires `Authorization: Bearer <jwt>`) |
| `GET`  | `/api/me/links` | The signed-in user's link history, newest first |
| `PATCH`| `/api/links/{short_id}` | Owner only. Body `{"is_active": false}` pauses a link, `true` resumes it |
| `POST` | `/api/links/claim` | Attach anonymously created links (proved by their claim tokens) to your account |
| `POST` | `/api/report` | Report a link as abusive (anyone; rate-limited). Several distinct reporters block the link |
| `DELETE`| `/api/links/{short_id}` | Owner only. Permanently deletes a link and its click events (`204`) |
| `POST` | `/api/auth/logout-all` | Revokes every session of the signed-in account (`204`) |
| `GET`  | `/health/live` | Liveness probe — process is alive; also reports the deployed `commit` |
| `GET`  | `/health/ready` | Readiness probe — verifies Postgres + Redis reachable |
| `GET`  | `/docs` | OpenAPI Swagger UI (auto-generated) |

> `POST /api/shorten` stays fully anonymous. Sign-in is only needed for history and pause/resume.

<details>
<summary><b> POST <code>/api/shorten</code> — request & response</b></summary>

**Request:**
```json
{
  "original_url": "https://example.com/very/long/path",
  "custom_alias": "my-link",
  "expires_in_value": 7,
  "expires_in_unit": "days"
}
```

`expires_in_unit` accepts `"minutes"`, `"hours"`, or `"days"`. Legacy `expires_in_days` is still accepted for backwards compatibility.

**Response (201 Created):**
```json
{
  "short_id": "my-link",
  "short_url": "https://snapit-api.onrender.com/my-link",
  "original_url": "https://example.com/very/long/path",
  "custom_alias": "my-link",
  "created_at": "2026-05-20T10:15:00Z",
  "expires_at": "2026-05-27T10:15:00Z"
}
```

**Error codes:** `400` invalid URL or alias · `409` alias already taken · `429` rate limited

</details>

<details>
<summary><b> GET <code>/api/analytics/{short_id}</code> — enriched response</b></summary>

```json
{
  "short_id": "my-link",
  "original_url": "https://example.com/...",
  "click_count": 142,
  "created_at": "2026-05-20T10:15:00Z",
  "last_accessed_at": "2026-05-22T14:38:21Z",
  "expires_at": "2026-05-27T10:15:00Z",
  "is_expired": false,
  "by_device": [
    { "label": "desktop", "count": 89 },
    { "label": "mobile", "count": 51 },
    { "label": "tablet", "count": 2 }
  ],
  "by_browser": [
    { "label": "Chrome 124.0.0", "count": 76 },
    { "label": "Safari 17.4", "count": 33 },
    { "label": "Mobile Safari 17.4", "count": 28 }
  ],
  "by_os": [
    { "label": "Mac OS X 10.15.7", "count": 64 },
    { "label": "iOS 17.4.1", "count": 28 },
    { "label": "Windows 10", "count": 25 }
  ],
  "by_referrer": [
    { "label": "https://twitter.com/", "count": 18 },
    { "label": "https://news.ycombinator.com/", "count": 12 }
  ],
  "recent_clicks": [
    {
      "occurred_at": "2026-05-22T14:38:21Z",
      "device": "mobile",
      "browser": "Mobile Safari 17.4",
      "os": "iOS 17.4.1",
      "referrer": "https://twitter.com/"
    }
  ]
}
```

</details>

<details>
<summary><b> POST <code>/api/auth/register</code> · <code>/api/auth/login</code> — accounts</b></summary>

**Request:**
```json
{ "username": "alice", "password": "at-least-8-chars" }
```

Usernames are 3-32 chars (`a-z 0-9 . _ -`, case-insensitive). Google-only accounts have no password and sign in with the Google button.

**Response (`201` register / `200` login):**
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "user": { "id": 1, "username": "alice", "email": null, "display_name": "alice" }
}
```

Send the token on later calls as `Authorization: Bearer <jwt>`.

**Error codes:** `401` invalid credentials (same message for unknown user and wrong password) · `409` username taken · `422` validation · `429` too many attempts

</details>

<details>
<summary><b> GET <code>/api/me/links</code> and PATCH <code>/api/links/{short_id}</code> — history & pause/resume</b></summary>

**`GET /api/me/links?limit=100&offset=0`** (requires bearer token)

```json
{
  "total": 2,
  "items": [
    {
      "short_id": "my-link",
      "short_url": "https://snapit-api.onrender.com/my-link",
      "original_url": "https://example.com/very/long/path",
      "custom_alias": "my-link",
      "created_at": "2026-05-20T10:15:00Z",
      "expires_at": null,
      "click_count": 142,
      "last_accessed_at": "2026-05-22T14:38:21Z",
      "is_active": true,
      "is_expired": false
    }
  ]
}
```

**`PATCH /api/links/{short_id}`** with `{"is_active": false}` pauses the link and returns the updated item. Visitors then receive `403 This link has been disabled by its owner` until it is resumed with `{"is_active": true}`.

**Error codes:** `401` not signed in · `404` link doesn't exist **or isn't yours** (ownership is never leaked)

</details>

---

## 5. Database Schema

### Table: `urls` (dimension)

| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `bigint` | PK, autoincrement |
| `original_url` | `varchar(2048)` | Not null |
| `short_id` | `varchar(64)` | **Unique, indexed** (hot-path lookup) |
| `custom_alias` | `varchar(64)` | Unique, indexed, nullable |
| `created_at` | `timestamptz` | Default `now()` |
| `expires_at` | `timestamptz` | Indexed (for cleanup jobs), nullable |
| `click_count` | `integer` | Default 0, bumped by consumer in batches |
| `last_accessed_at` | `timestamptz` | Nullable, updated by consumer |
| `user_id` | `bigint` | FK → `users.id` `ON DELETE SET NULL`, nullable (NULL = anonymous link) |
| `is_active` | `boolean` | Default true. `false` = paused by owner; redirects return 403 |
| `is_blocked` | `boolean` | Default false. `true` = removed after abuse reports; redirects return 403 and the owner cannot resume it |
| `claim_token_hash` | `varchar(64)` | sha256 of the secret given to an anonymous creator so they can claim the link later; cleared once claimed |

### Table: `users` (optional accounts)

| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `bigint` | PK |
| `username` | `varchar(32)` | Unique, nullable (Google-only accounts have none) |
| `email` | `varchar(320)` | Unique, nullable |
| `display_name` | `varchar(128)` | Nullable |
| `password_hash` | `varchar(256)` | scrypt; NULL for Google-only accounts |
| `google_sub` | `varchar(64)` | Unique, nullable |
| `created_at` | `timestamptz` | Default `now()` |

RLS is enabled on `users`, `urls` and `click_events` at startup, so Supabase's public REST API can never expose password hashes or click data (the backend's own database role bypasses RLS). `init_db()` also adds the new `urls` columns to existing databases with `ADD COLUMN IF NOT EXISTS`, so upgrading needs no manual migration.

### Table: `click_events` (fact)

One row per redirect. Materialized asynchronously by the stream consumer.

| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `bigint` | PK, autoincrement |
| `short_id` | `varchar(64)` | FK → `urls.short_id` `ON DELETE CASCADE`, indexed |
| `occurred_at` | `timestamptz` | When the click happened (parsed from event timestamp) |
| `device` | `varchar(32)` | desktop · mobile · tablet · bot |
| `browser` | `varchar(64)` | e.g. `"Chrome 124.0.0"` |
| `os` | `varchar(64)` | e.g. `"iOS 17.4.1"` |
| `user_agent` | `varchar(512)` | Raw UA string (truncated) |
| `referrer` | `varchar(512)` | Document referrer (truncated) |

**Indexes:** composite `(short_id, occurred_at)` for fast per-link time-series queries.

---

## 6. Quick Start — Local Development

The entire stack is containerized for zero-friction setup.

```bash
# Clone
git clone https://github.com/simply-mihir/SnapIT.git
cd SnapIT

# Boot the stack (Postgres + Redis + Backend + Frontend)
docker compose up --build
```

**Access points:**
-  Frontend → [http://localhost:3000](http://localhost:3000)
-  Backend API → [http://localhost:8000](http://localhost:8000)
-  Swagger UI → [http://localhost:8000/docs](http://localhost:8000/docs)
-  Postgres → `localhost:5432` *(user: `postgres` / pass: `postgres`)*
-  Redis → `localhost:6379`

The backend auto-creates DB tables on first boot via `init_db()` for local-dev convenience.

**Accounts locally:** username + password sign-in works out of the box (with `APP_ENV=development` and no `JWT_SECRET`, a random per-process secret is generated, so sessions reset on restart). To try Google sign-in, set `GOOGLE_CLIENT_ID` on the backend and add `http://localhost:3000` under *Authorized JavaScript origins* in your Google OAuth client.

---

## 7. Running Tests

The test suite transparently swaps Postgres for SQLite (`aiosqlite`) and Redis for `fakeredis`, so tests run entirely offline — no Docker needed.

```bash
cd backend

# Create + activate a virtualenv
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install dependencies (includes pytest + fakeredis)
pip install -r requirements.txt

# Run
pytest -q
```

55 tests cover shorten/redirect, custom alias collisions, invalid URLs, reserved aliases, expiration handling, click-count analytics, and the accounts feature: register / login, Google sign-in (mocked), ownership isolation, anonymous shortening staying unchanged, pause → `403` even when the link was cached, resume → `302`, and the email flows (confirm address, forgot / reset password, single-use links, no account enumeration, per-address mail limits). Hardening is covered too: JWT-secret rules, spoofed `X-Forwarded-For`, per-account login throttling, owner-only analytics, link deletion, session revocation, blocked destinations, the pause/cache race, friendly error pages and click retention. The same suite runs on every push in GitHub Actions (Python 3.11).

---

## 8. Project Structure

```text
SnapIT/
├── .github/workflows/deploy.yml          # CI/CD: test → build → deploy → verify live commit
├── backend/
│   ├── app/
│   │   ├── main.py                       # FastAPI app + lifespan (DB, cache, consumer)
│   │   ├── observability.py              # OpenTelemetry setup
│   │   ├── core/                         # config, utils, exceptions, security (scrypt + JWT)
│   │   ├── db/database.py                # async SQLAlchemy engine + session + startup migration
│   │   ├── models/
│   │   │   ├── url.py                    # URL ORM model (user_id, is_active)
│   │   │   ├── user.py                   # User ORM model (optional accounts)
│   │   │   ├── click_event.py            # ClickEvent fact table model
│   │   │   └── report.py                 # LinkReport (abuse reports)
│   │   ├── schemas/
│   │   │   ├── url.py                    # Shorten / analytics request + response models
│   │   │   └── auth.py                   # Auth + link-history models
│   │   ├── services/
│   │   │   ├── cache.py                  # Redis cache-aside helpers
│   │   │   ├── rate_limiter.py           # Per-IP fixed-window limiter
│   │   │   ├── url_service.py            # Core business logic (+ history, pause/resume)
│   │   │   ├── auth_service.py           # Register, login, Google token verification
│   │   │   ├── safe_browsing.py          # Optional Google Safe Browsing lookup
│   │   │   ├── retention.py              # Daily click-event purge
│   │   │   ├── event_producer.py         # Redis Streams producer (XADD)
│   │   │   └── event_consumer.py         # Background consumer (XREADGROUP)
│   │   └── routes/
│   │       ├── shorten.py                # /api/shorten, /api/analytics, /api/me/links, /api/links
│   │       ├── auth.py                   # /api/auth/*
│   │       ├── redirect.py               # / hot path
│   │       ├── health.py                 # /health/live + /health/ready
│   │       └── deps.py                   # FastAPI deps (service factory, current user)
│   ├── tests/                            # pytest suite (SQLite + fakeredis): API + accounts
│   └── Dockerfile
├── frontend/
│   ├── pages/                            # index.js (home), login.js, history.js, report.js, _app.js, _document.js
│   ├── components/                       # Layout, ShortenerForm (with QR), ThemeToggle, ui
│   ├── context/AuthContext.js            # Optional sign-in state (token in localStorage)
│   ├── lib/api.js                        # fetch wrapper (JSON, bearer token, error details)
│   ├── styles/globals.css                # Tailwind + custom palette
│   └── Dockerfile
├── docs/
│   ├── demo.gif                          # Demo recording shown at the top of this README
│   ├── screenshots/                      # UI screenshots (home, login, history, account, forgot/reset, report)
│   ├── grafana/service-health.json       # Dashboard-as-code
│   ├── grafana-dashboard.png             # Dashboard screenshot
│   └── design/
│       ├── id-generation.md              # Base62 vs Snowflake design note
│       └── accounts-and-history.md       # Accounts / history / pause-resume roadmap + decisions
└── docker-compose.yml
```

---

## 9. Environment Configuration

Backend (`backend/.env.example`):

| Variable | Purpose |
| :--- | :--- |
| `DATABASE_URL` | Async SQLAlchemy URL — `postgresql+asyncpg://...` |
| `REDIS_URL` | Redis connection (use `rediss://` for TLS) |
| `BASE_URL` | Public origin used to build returned short URLs |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins |
| `RATE_LIMIT_MAX_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | Per-IP throttle |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `DB_POOL_TIMEOUT` | SQLAlchemy connection pool (defaults `10` / `20` / `30` s). Lower them if your database caps connections, as Supabase's free tier does |
| `CACHE_DEFAULT_TTL` | Default Redis TTL for cached URLs (seconds) |
| `JWT_SECRET` | **Required outside development**, at least 32 characters (the app refuses to boot otherwise, whatever `APP_ENV` says about the default). e.g. `openssl rand -hex 32` |
| `TRUSTED_PROXY_COUNT` | Reverse proxies in front of the app (default `1`). The client IP is the Nth entry from the right of `X-Forwarded-For`. **On Render use `3`** (its requests arrive as `client, Cloudflare edge, Render proxy`). Use `0` to ignore the header |
| `BLOCKED_DOMAINS` | Comma-separated domains that cannot be shortened (subdomains included). Loopback / private IPs, `localhost` and links back to the service itself are always refused |
| `BREVO_API_KEY` | Brevo (free tier, 300 emails/day) API key. Empty = email features are off and hidden |
| `EMAIL_FROM` / `EMAIL_FROM_NAME` | Sender address (must be verified in Brevo) and display name |
| `FRONTEND_URL` | Public frontend origin used for the links inside emails (e.g. `https://your-site.netlify.app`) |
| `SAFE_BROWSING_API_KEY` | Optional Google Safe Browsing key. When set, destinations flagged as malware / phishing are refused at creation (fails open if the API is down) |
| `REPORT_BLOCK_THRESHOLD` | Distinct reporters needed to block a link automatically (default `5`) |
| `REPORT_RATE_LIMIT_MAX_REQUESTS` | Max abuse reports per IP per rate-limit window (default `5`) |
| `CLICK_RETENTION_DAYS` | Click events older than this are deleted daily (default `90`, `0` keeps everything) |
| `GOOGLE_CLIENT_ID` | Optional. Google OAuth *Web* client ID; enables "Continue with Google". Add your Netlify URL under *Authorized JavaScript origins* |
| `JWT_EXPIRE_DAYS` | Session lifetime in days (default `30`) |
| `AUTH_RATE_LIMIT_MAX_REQUESTS` | Max register / login attempts per IP per rate-limit window (default `10`) |
| `SHORT_ID_LENGTH` | Base62 length (default 7 → 62⁷ ≈ 3.5T keyspace) |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Grafana Cloud OTLP gateway URL |
| `OTEL_EXPORTER_OTLP_HEADERS` | `Authorization=Basic <base64>` for OTLP auth |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | `http/protobuf` |
| `OTEL_SERVICE_NAME` | e.g. `snapit-backend` |
| `OTEL_RESOURCE_ATTRIBUTES` | `service.namespace=snapit,deployment.environment=production` |

Frontend (`frontend/.env.example`):

| Variable | Purpose |
| :--- | :--- |
| `NEXT_PUBLIC_API_URL` | Backend origin (used by the browser) |

---

## 10. Free-Tier Deployment Guide

Deploying SnapIT for **$0/month**:

| Component | Provider | Compute | I/O |
| :--- | :--- | :--- | :--- |
| Backend (FastAPI) | Render Web Service | 0.5 vCPU · 512 MB RAM<br/>750 hours uptime / month | 5 GB egress / month |
| Database (Postgres) | Supabase | 60 connections (pooler) | 500 MB storage<br/>2 GB egress / month |
| Cache + Streams (Redis) | Upstash | 256 MB storage | 500K commands / month |
| Frontend (Next.js) | Netlify | static (CDN-served) | 100 GB bandwidth / month |
| Observability | Grafana Cloud | fully hosted | 10K metrics<br/>50 GB traces<br/>14 days retention |
| Keep-alive | cron-job.org<br/>+ Supabase `pg_cron`<br/>+ GitHub Actions | fully hosted | 14,400 executions / day<br/>(`pg_cron` and Actions are free) |
| CI/CD | GitHub Actions | hosted runners | free for public repos |

### Setup steps

1. **Postgres (Supabase):** Create a project → Connect → use the **Transaction Pooler** URL (port 6543). Change prefix to `postgresql+asyncpg://`. Enable RLS via `ALTER TABLE urls ENABLE ROW LEVEL SECURITY;` in SQL Editor (the app enables it on the `users` table by itself at startup).

2. **Redis (Upstash):** Create a free Redis DB → enable eviction → copy the `rediss://` URL.

3. **Backend (Render):** New Web Service → Root directory `backend/` → Health check path `/health/ready`. Set env vars (see § 9), including **`JWT_SECRET`** (required: the app refuses to start in production without it; generate one with `openssl rand -hex 32`).

4. **Frontend (Netlify):** Import repo → Base directory `frontend/` → Build cmd `npm run build` → Publish `.next`. Add `NEXT_PUBLIC_API_URL`.

5. **Observability (Grafana Cloud):** Sign up → create OTLP token with `metrics:write`, `traces:write` scopes → set the five `OTEL_*` env vars on Render → import `docs/grafana/service-health.json` as a dashboard.

6. **Keep-alive (cron-job.org):** Create a job hitting `https://<your-backend>.onrender.com/health/ready` every 10 minutes. This prevents Render's 15-minute cold-start sleep AND keeps Supabase from auto-pausing after 7 days of idle.

7. **Supabase keep-alive (cron-job.org, no repo/Render dependency):** Create a second cron-job.org job, every 12 hours:
   - URL: `https://<project-ref>.supabase.co/rest/v1/urls?select=id&limit=1`
   - Method: `GET`
   - Headers: `apikey: <publishable or anon key>` (Supabase → Project Settings → API Keys; this key is public by design). Add `Authorization: Bearer <key>` only if you use the legacy JWT-style `anon` key, because new `sb_publishable_…` keys are not valid Bearer tokens. **Never** use the `secret` / `service_role` key
   - Expect status `200` (RLS returns `[]`, which still counts as a request to the project). Enable failure notifications.

8. **CI/CD (GitHub Actions):** [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) runs on every push to `main`: backend tests → frontend build → redeploy Render → wait until the live backend reports the pushed commit (`/health/live` includes `commit`). Watch it on the repo's **Actions** tab or the **Deployments** panel on the repo home page. Pull requests only run tests + build. One-time setup:
   - **Render:** service → Settings → *Deploy Hook* → copy the URL. Also set *Auto-Deploy* to **Off** so the workflow is the only thing deploying (otherwise every push deploys twice, and untested code can ship).
   - **Netlify:** leave Netlify's normal Git integration on and do **not** add a build hook (see [Netlify credits](#netlify-credits)).
   - **GitHub:** repo → Settings → Secrets and variables → Actions:

     *Secrets* tab (hook URLs act like passwords):

     | Secret | Value |
     | :--- | :--- |
     | `RENDER_DEPLOY_HOOK_URL` | Render deploy hook URL |

     *Variables* tab (public URLs, shown as deployment links):

     | Variable | Value |
     | :--- | :--- |
     | `BACKEND_URL` | `https://<your-backend>.onrender.com` (no trailing slash) |
     | `FRONTEND_URL` | `https://<your-site>.netlify.app` |

9. **Google sign-in (optional):** In [Google Cloud Console](https://console.cloud.google.com) → *Google Auth Platform*: configure Branding (app name + support email) and publish the app → *Clients* → **Create client** → type *Web application* → add your Netlify URL (and `http://localhost:3000` for local dev) under **Authorized JavaScript origins** → copy the **Client ID** into Render as `GOOGLE_CLIENT_ID`. The frontend picks it up from `/api/auth/config`, so no Netlify variable is needed. Without it, the Google button is simply hidden and username + password sign-in still works.

10. **Email for password reset (optional):** create a free [Brevo](https://www.brevo.com) account → *Senders, Domains & Dedicated IPs* → add and verify one sender address (you click a link Brevo emails you; no domain needed) → *SMTP & API* → create an **API key** → on Render set `BREVO_API_KEY`, `EMAIL_FROM` (the verified sender) and `FRONTEND_URL` (your Netlify URL), then use *Manual Deploy → Deploy latest commit*. Render only loads new variables on a deploy, not on *Restart*. Without a custom domain, some mail providers may file the messages under spam. Create the key with *No expiration* (and *Restricted* access: only **Transactional email**). Brevo still disables any key that goes 90 days without a request, which step 11 prevents.

11. **Keep the Brevo API key alive (no manual rotation):** Brevo disables an API key after **90 days without a request**, even if it has no expiry date, and password-reset mail can be rare. Three independent layers prevent that, so no single service has to keep working:
    - **In the backend** (`services/email_keepalive.py`): one read-only Brevo call (`GET /v3/smtp/blockedContacts?limit=1`) every time the service starts and once a day while it runs. Failures are logged as `Brevo keep-alive got HTTP …` and never break anything.
    - **GitHub Actions** (`.github/workflows/keepalive.yml`): every Monday it requests `/health/ready`, which wakes the sleeping free-tier backend so the startup call above always happens. It needs the `BACKEND_URL` repository variable (already used by the deploy workflow). GitHub disables scheduled workflows in a repository with no commits for 60 days, so do not rely on this layer alone.
    - **Supabase `pg_cron`** (independent of GitHub): run this once in *Supabase → SQL Editor*. It installs the two built-in extensions and schedules a request every third day at 06:00 UTC:

      ```sql
      create extension if not exists pg_cron with schema pg_catalog;
      create extension if not exists pg_net  with schema extensions;

      select cron.schedule(
        'snapit-wake-backend',
        '0 6 */3 * *',
        $$select net.http_get(
            url := 'https://<your-backend>.onrender.com/health/ready',
            timeout_milliseconds := 60000)$$
      );
      ```

      Check it with `select jobid, jobname, schedule, active from cron.job;`. To fire it once by hand, run the same `net.http_get(...)` and then `select status_code, left(content, 80) from net._http_response order by id desc limit 1;` (expect `200` and `{"status":"ok","checks":{"db":true,"redis":true}}`). Remove it with `select cron.unschedule('snapit-wake-backend');`. It touches none of your tables and sends no secrets. The cron-job.org ping from step 6 also wakes the backend if you set that up; this one just does not depend on any account outside Supabase.


### Netlify credits

Netlify's free plan is credit-based: every **production deploy costs 15 credits** out of a small monthly allowance, and when it runs out, production deploys are paused until the next billing cycle (the live site keeps serving). To make a month of development fit:

- **One trigger only.** Netlify's Git integration builds on every push. Do not also add a Netlify build hook from GitHub Actions: every commit then builds twice.
- **Skip commits that do not touch the frontend.** [`frontend/netlify.toml`](frontend/netlify.toml) has an `ignore` command that compares `frontend/` between the last built commit and the new one. README, docs, backend and workflow-only commits are skipped, and skipped builds are free.
- Deploy Previews only run for pull requests, so they cost nothing unless you open one.

---

## 11. Observability

Production traffic is fully instrumented via OpenTelemetry, with traces and metrics exported to Grafana Cloud over OTLP.

![SnapIT Grafana dashboard](docs/grafana-dashboard.png)

**What's emitted:**
-  **Distributed traces** — per-request flame graphs spanning FastAPI → SQLAlchemy → asyncpg → Redis
-  **Histogram metrics** — request duration P50/P95/P99 by method and status code
-  **Counter metrics** — request volume, error rate, status code distribution
-  **System metrics** — CPU utilization, memory (RSS), Python GC activity by generation

**Dashboard layout** (11 panels):

| Row | Panels |
| :--- | :--- |
| KPIs | Active Requests · Request Rate · Error Rate · P95 Latency |
| Application | Request Rate by Method · Latency Percentiles (P50/P95/P99) |
| Infrastructure | CPU Utilization · Memory (RSS %) |
| Diagnostics | Status Code Distribution · Python GC Collections |
| Drill-in | Active Requests by Method |

The dashboard config is committed at [`docs/grafana/service-health.json`](docs/grafana/service-health.json) and can be re-imported into any Grafana instance.

---

## 12. Analytics Pipeline

Click analytics are decoupled from the redirect hot path via Redis Streams. Each redirect publishes a click event; a background consumer drains the stream, parses User-Agent strings, and materializes events into the `click_events` fact table.

**Key components:**

| File | Role |
| :--- | :--- |
| [`event_producer.py`](backend/app/services/event_producer.py) | Non-blocking `XADD` from redirect handler |
| [`event_consumer.py`](backend/app/services/event_consumer.py) | Batched `XREADGROUP` + bulk-insert + `XACK` |
| [`click_event.py`](backend/app/models/click_event.py) | ORM model — composite index `(short_id, occurred_at)` |

**Delivery semantics:** at-least-once, via Redis consumer groups. `XACK` fires only after successful DB commit — crashes redeliver, never lose.

**Exposed via API:** `GET /api/analytics/{short_id}` returns aggregated breakdowns (device, browser, OS, top referrers) plus the 10 most recent click events with full dimensions. For links owned by an account only the owner can read it; anonymous links return aggregate counts only.

For an architectural deep-dive, see [Release v1.3.0](https://github.com/simply-mihir/SnapIT/releases/tag/v1.3.0).

---

## 13. Production Notes

The service is production-deployed, but a few items would tighten it further before scaling beyond current traffic:

- **Migrations:** `init_db()` runs on startup for zero-friction dev and current production needs; it also applies the small idempotent `ADD COLUMN IF NOT EXISTS` changes the accounts feature needs. Swap for explicit Alembic migrations once schema changes become frequent.
- **Accounts — known limits:** sessions are JWTs kept in the browser's `localStorage` (30 days). "Sign out on all devices" revokes them server-side, but password reset and email verification work through Brevo when it is configured (without it those features are simply hidden). Links created anonymously on a browser can be claimed after signing in, but only from the same browser profile that created them (the proof is stored in its `localStorage`).
- **Secrets:** rotating `JWT_SECRET` signs everyone out. Keep Render's *Auto-Deploy* off so only the CI workflow deploys tested commits.
- **High Availability:** the backend is stateless (state lives in Postgres + Redis), so it scales horizontally without code changes. To go from single-instance to multi-instance, run Uvicorn with multiple workers behind a reverse proxy. Redis consumer groups automatically load-balance the click-event stream across all consumers.
- **Consumer isolation:** the Redis Streams consumer currently runs in-process with FastAPI. Splitting it into a dedicated worker service would let the redirect dyno and analytics worker scale independently — same `XREADGROUP` flow, just a separate process.
- **Data retention:** click events older than `CLICK_RETENTION_DAYS` (default 90) are deleted daily by a background task. Expired URL rows are kept so their short IDs stay reserved; add a cleanup job if you want them removed.
- **Abuse:** defences are per-IP rate limits, `BLOCKED_DOMAINS`, refusal of internal / self-referencing targets, optional Safe Browsing at creation time (existing links are not re-scanned), and the report form. Reports are stored in the `link_reports` table; review them in the Supabase table editor. Automatic blocking can be gamed by several reporters, so keep `REPORT_BLOCK_THRESHOLD` above what one person could muster.
- **Consumer block tuning:** `BLOCK_MS` is 45 seconds — sized to keep the Redis command count well within Upstash's free tier while preserving at-least-once semantics. Tune it in `services/event_consumer.py` if you need fresher analytics.
- **Observability cost tuning:** OpenTelemetry's metric export interval is set to 60s (vs. the SDK default of 15s) and OTLP exports use gzip compression — sized to keep outbound telemetry within Render's free-tier 5 GB/month egress cap while preserving 100% trace sampling. Observability cost is tuned against actual platform limits, not set-and-forget — metric cadence and on-wire compression are deliberate engineering decisions, not defaults.

---

## 14. Design Documents

In-depth rationale for non-obvious architectural choices lives in [`docs/design/`](docs/design/):

- [**Accounts, history & pause/resume**: roadmap and design decisions](docs/design/accounts-and-history.md)
- [**Short ID generation**: Base62 vs Snowflake vs UUID](docs/design/id-generation.md) — why we picked 7-character random Base62 with collision retry, and when we'd revisit.

---

## 15. License

MIT — see [LICENSE](LICENSE).

---

<div align="center">
  <sub>Built by <a href="https://github.com/simply-mihir">@simply-mihir</a> · Live at <a href="https://snapit-url-shortener.netlify.app">snapit-url-shortener.netlify.app</a></sub>
</div>
