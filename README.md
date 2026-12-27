<div align="center">
  <img src="frontend/public/logo-light.png" alt="Krikbuzz Live logo" width="420" />
  <p><strong>Real-time, mobile-first cricket match centre built for sub-second live updates, race-free WebSocket replay, predictions, moderated fan chat, and grounded AI Q&amp;A.</strong></p>

  <p>
    <a href="https://13.233.201.244.sslip.io/matches/demo"><strong>Live Demo</strong></a> ·
    <a href="ARCHITECTURE.md"><strong>Architecture</strong></a> ·
    <a href="contracts/openapi.json"><strong>OpenAPI Contract</strong></a>
  </p>

  <p>
    <img src="https://img.shields.io/badge/Next.js-16-000000?logo=next.js&logoColor=white" alt="Next.js 16" />
    <img src="https://img.shields.io/badge/FastAPI-Python%203.13-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/PostgreSQL-17-336791?logo=postgresql&logoColor=white" alt="PostgreSQL 17" />
    <img src="https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white" alt="Redis 7" />
    <img src="https://img.shields.io/badge/Nginx-Load%20Balanced-009639?logo=nginx&logoColor=white" alt="Nginx" />
    <img src="https://img.shields.io/badge/PWA-Offline%20Scorecard-962305" alt="PWA Ready" />
  </p>
</div>

> **Disclaimer:** Match data (`demo`) is generated continuously by an internal cricket simulator advancing every **2.5 seconds** (looping across games without ever resetting the global monotonic sequence `seq`). It does not represent real-world cricket fixtures, and predictions award virtual points only.

---

## Table of Contents

- [UI Screenshots](#ui-screenshots)
- [Key Features](#key-features)
- [Architecture](#architecture)
- [Quick Start](#quick-start)
- [API & WebSocket Contract](#api--websocket-contract)
- [Frontend Routes](#frontend-routes)
- [Verification & Benchmarks](#verification--benchmarks)
- [Configuration](#configuration)
- [Project Structure](#project-structure)
- [Known Limitations](#known-limitations)

---

## UI Screenshots

> *Live captures of the current match centre running against Docker Compose (`http://127.0.0.1:8080/matches/demo`) — featuring **Light / Dark mode**, the **KrikbuzzLive** header logo, **Innings highlights**, **Fan pulse**, and **Voice Ask the Match**.*

### Desktop Match Centre (`1280px`)
| Light Mode (Daylight Cream & Terracotta) | Dark Mode (Live Wicket Update) |
| :---: | :---: |
| ![Desktop Match Centre Light Mode](docs/screenshots/desktop-match.png) | ![Desktop Match Centre Dark Mode](docs/screenshots/desktop-dark.png) |

### Mobile Match Centre (`390px`)
| Live Score, Segmented Tabs & Ball Feed | Ask the Match (Grounded Answer + Voice) |
| :---: | :---: |
| ![Mobile Match Centre](docs/screenshots/mobile-match.png) | ![Mobile Ask the Match](docs/screenshots/mobile-ask.png) |

---

## Key Features

- **Always-Live Match Simulator:** Singleton worker under a PostgreSQL advisory lock committing deliveries, score snapshots, batting/bowling stats, outbox events, and AI jobs atomically every `2.5s`.
- **Sub-Second Multi-Instance Realtime:** Two FastAPI instances (`api` + `api2`) behind Nginx with Redis Pub/Sub wakeups and ordered DB reconciliation; native WebSocket `/ws?matchId=demo&since=N` replays missed deliveries in strict order before live frames.
- **Auth & RBAC:** Argon2id password hashing, JWT Bearer authentication (`fan` / `admin` enforced server-side), signup cannot escalate roles, and admin-only `POST /api/matches/{id}/simulate`.
- **Next-Over Predictions & Leaderboard:** Predict `0-5`, `6-10`, or `11+` runs before an over starts; locks on the first delivery (including wides/no-balls); awards `10` (exact), `3` (adjacent), or `0` (miss) points idempotently with deterministic live rankings.
- **Moderated Fan Chat:** Atomic Redis rolling-window rate limit (**5 attempts / 10 seconds** → `429`), LLM moderation before persistence or broadcast (English, Hinglish & Marathi tested; abuse → `422`, provider outage fails closed → `503`).
- **Grounded AI Commentary & Ask the Match:** Asynchronous commentary worker with immediate factual fallback provenance (`commentarySource: "fallback" | "ai"`). **Ask the Match** uses 8 allowlisted read-only tools over repeatable-read snapshots with prompt-injection defense and explicit refusals for unsupported questions.
- **Verified Innings Summaries & Highlights:** Persisted 3-highlight innings summaries via `GET /api/matches/{id}/summary`, rendered in a live **Innings highlights** card with an Innings 1 / Innings 2 switcher.
- **Fan Pulse & Prediction Streak:** Live prediction streak, exact-hit rate, and settled count (from personal prediction history) plus quick session-local **4 / 6 / W / Pressure** reaction controls.
- **Runs-per-Over Manhattan Chart & Match Strips:** Interactive over-by-over bar chart with wicket markers, **chase progress bar**, **recent overs strip**, **over-end summary banners**, and **partnership & Fall of Wickets**.
- **Real Live Cricket News:** Aggregated **BBC Sport** and **ESPNcricinfo** cricket RSS feeds via `GET /api/news` (5-minute cache, real thumbnails, publication times, and direct article links).
- **Responsive Light & Dark UI:** Next.js 16 + TypeScript match centre with Light and Dark modes, persistent theme toggle, Space Grotesk / Geist / Geist Mono (`tabular-nums`), per-outcome delivery cards, keyboard navigation, and responsive layouts (`320–1280+px`).
- **Offline PWA Scorecard:** Web App Manifest + Service Worker caching only static shell assets and the last public match snapshot (never auth, predictions, chat, or WebSockets).
- **Voice Ask the Match:** Browser-native Web Speech API input for **Ask the Match** with transcript review before sending and clean text fallback.
- **Consented Wicket Push Alerts:** Opt-in Web Push subscription API (`/api/push/config`, `/api/matches/{id}/push/subscribe`), service worker notification handler, and per-wicket deduplication via `last_wicket_seq` (requires VAPID keys to send live notifications).

---

## Architecture

```mermaid
flowchart LR
  UI["Next.js 16 / TypeScript PWA"] <-->|"HTTP + native WS"| LB["Nginx Reverse Proxy (:8080)"]
  LB <--> API1["FastAPI api"]
  LB <--> API2["FastAPI api2"]
  API1 <--> PG[("PostgreSQL 17 (Source of Truth)")]
  API2 <--> PG
  SIM["Singleton Simulator (2.5s)"] --> PG
  PG --> OUT["Ordered Outbox Publisher"]
  OUT --> REDIS[("Redis 7 Pub/Sub & Rate Limit")]
  REDIS --> API1
  REDIS --> API2
  PG --> AI["Commentary Worker (profile: ai)"]
  AI --> LLM["Gemini / Groq LLM"]
  API1 --> LLM
  API2 --> LLM
```

- **PostgreSQL is authoritative:** `matches.last_seq` increments transactionally (`last_seq + 1`), never via gapping DB sequences and never resetting across games.
- **Race-free replay:** WebSocket clients register before capturing the DB high-water cursor `H`, stream committed deliveries `since < seq <= H`, then drain buffered live events `seq > H` in strict ascending order.
- **No LLM on the live-score critical path:** Every delivery ships immediately with factual fallback commentary; verified AI updates arrive asynchronously keyed to ball `seq`.

---

## Quick Start

**Prerequisites:** Docker Desktop (Compose v2) and Node.js 24 (for secret generation and load tests).

```powershell
# 1. Generate .env with fresh random secrets (never overwrites an existing .env)
if (!(Test-Path .env)) {
    $db  = node -p "require('node:crypto').randomBytes(32).toString('hex')"
    $jwt = node -p "require('node:crypto').randomBytes(32).toString('hex')"
    (Get-Content .env.example) `
        -replace '^POSTGRES_PASSWORD=$', "POSTGRES_PASSWORD=$db" `
        -replace '^JWT_SECRET=$', "JWT_SECRET=$jwt" | Set-Content -Encoding ascii .env
}

# 2. (Optional) Add LLM keys in .env for live moderation, Ask, and commentary
#    LLM_PROVIDER=gemini | groq   LLM_MODEL=...   LLM_API_KEY=...
#    Optional failover: GROQ_PROVIDER=groq   GROQ_MODEL=...   GROQ_API_KEY=...

# 3. Build and start the full stack
docker compose up -d --build

# 4. Verify health & readiness
curl.exe -fsS http://127.0.0.1:8080/api/health
curl.exe -fsS http://127.0.0.1:8080/api/ready
```

Open **[http://127.0.0.1:8080/matches/demo](http://127.0.0.1:8080/matches/demo)**.

To also run the continuous background AI commentary worker (~24 calls/min at `2.5s` cadence):

```powershell
docker compose --profile ai up -d --build commentary
```

Stop services (preserving database volume):

```powershell
docker compose down
```

---

## API & WebSocket Contract

| Endpoint | Auth | Purpose |
|---|---|---|
| `GET /api/health` | Public | Exact liveness check: `{"status":"ok"}` |
| `GET /api/ready` | Public | `200 {"status":"ready"}` when fresh delivery ≤3s & Redis responds, else `503` |
| `POST /api/auth/signup` | Public | `{email, password, name}` → `201 {token, user}` (always `fan`) |
| `POST /api/auth/login` | Public | `{email, password}` → `200 {token, user}` |
| `GET /api/auth/me` | Bearer | Authenticated user profile |
| `GET /api/matches` | Public | List matches (`demo` snapshot) |
| `GET /api/matches/{id}` | Public | Consistent snapshot (`lastSeq`, `score`, `predictionWindow`, `recentBalls`) |
| `GET /api/matches/{id}/balls?since=N` | Public | Streamed committed balls with `seq > N` in ascending order |
| `GET /api/matches/{id}/scorecard` | Public | Batting & bowling arrays as of `asOfSeq` |
| `GET /api/matches/{id}/summary` | Public | 3 verified innings highlights (optional `gameNumber`, `innings`) |
| `POST /api/matches/{id}/predictions` | Bearer | `{innings, over, bucket}` (`0-5`, `6-10`, `11+`); optional `X-Game-Number` |
| `GET /api/matches/{id}/predictions/me` | Bearer | Personal prediction history and accuracy |
| `GET /api/matches/{id}/leaderboard` | Public | Game rankings (`total_points DESC, correct_predictions DESC, user_id ASC`) |
| `GET /api/matches/{id}/chat` | Public | Paginated approved chat history (`limit`, `before` / `after`) |
| `POST /api/matches/{id}/chat` | Bearer | Moderated chat (`422` abuse, `429` >5/10s, `503` provider unavailable) |
| `POST /api/matches/{id}/ask` | Public (quota) | Grounded match Q&A → `{answer, asOfSeq, gameNumber, tool, source}` |
| `POST /api/matches/{id}/simulate` | Admin Bearer | Generate one delivery through the exact simulator transaction |
| `GET /api/push/config` | Public | Report whether Web Push VAPID keys are configured and expose the public key |
| `POST /api/matches/{id}/push/subscribe` | Public | Register a consented HTTPS/loopback push subscription |
| `DELETE /api/matches/{id}/push/subscribe` | Public | Remove a push subscription |
| `GET /api/news?limit=8` | Public | Real live cricket news from BBC Sport & ESPNcricinfo RSS feeds (5-min cache) |
| `WS /ws?matchId=demo&since=N` | Public | Native RFC WebSocket; top-level `type: "ball"` & integer `seq`, replay before live |

See [contracts/openapi.json](contracts/openapi.json) for the machine-readable HTTP specification.

---

## Frontend Routes

| Route | Description |
|---|---|
| `/` & `/matches/demo` | Live match centre (scoreboard, chase bar, recent overs, commentary with over summaries, scorecard with FoW, Manhattan chart, highlights, fan pulse, predictions, chat, Ask + Voice, wicket alerts, real cricket news) |
| `/leaderboard` | Dedicated live & historical game rankings with a game switcher |
| `/login` & `/signup` | Accessible auth forms with password visibility toggle |
| `/profile` | Personal prediction history and accuracy |
| `/admin` | Server-authorized admin panel for manual simulation and service readiness |

---

## Verification & Benchmarks

```powershell
# Backend unit tests (33 tests)
docker compose exec -T api python -m unittest discover -s tests -v

# DB integration, auth, RBAC, predictions & concurrency (disposable scratch DB)
docker compose exec -T api python -m tests.run_db

# Phase 5 delayed commentary, WS replay, leases, Ask tools & quotas
docker compose exec -T -e KRIK_PHASE5=1 -e KRIK_LIVE_PROVIDER=0 api python -m tests.run_db

# REST + native WS replay contract check
node load-tests/contract.mjs http://127.0.0.1:8080

# Single-pool 50-client native WS load & reconnect replay (61s)
node load-tests/baseline.mjs http://127.0.0.1:8080

# Dual-instance test (25 clients on api1 + 25 on api2 + cross-instance reconnects)
node load-tests/multi-instance.mjs http://127.0.0.1:8080

# Frontend TypeScript check
docker compose exec frontend npm run check
```

### Observed Local Compose Benchmarks (25 December 2026)

| Suite | Clients | Expected / Received | Missing / Dupes / OOO | p50 / p95 / max | Reconnects |
|---|---:|---:|---:|---:|---|
| `baseline.mjs` (`http://127.0.0.1:8080`, local) | 50 | 1,200 / 1,200 (`61.03s`) | 0 / 0 / 0 | 39 / 61 / **68 ms** | 10/10 (≥4 replayed each) |
| `baseline.mjs` (`https://13.233.201.244.sslip.io`, AWS) | 50 | 1,200 / 1,200 (`61.17s`) | 0 / 0 / 0 | 29 / 57 / **65 ms** | 10/10 (≥5 replayed each) |
| `multi-instance.mjs` (25 `api1` + 25 `api2`, local) | 50 | 650 / 650 (`32s`) | 0 / 0 / 0 | 31 / 50 / **51 ms** | 10/10 cross-instance (`api1 ↔ api2`) |

- **Backend unit tests:** 33 / 33 passed (`1.468s`).
- **Max inter-delivery gap:** `2,508 ms` (target `< 3,000 ms`).

---

## Configuration

Copy [.env.example](.env.example) to `.env` (gitignored):

| Variable | Default | Notes |
|---|---|---|
| `POSTGRES_PASSWORD` | *(required)* | Random 64-hex secret; tied to the `pgdata` volume |
| `JWT_SECRET` | *(required)* | Independent random 64-hex signing key |
| `BALL_INTERVAL_SECONDS` | `2.5` | Must be `> 0` and `< 3` |
| `PUBLIC_ORIGIN` | `http://localhost:8080,http://127.0.0.1:8080` | Allowed exact browser Origins |
| `LLM_PROVIDER` / `LLM_MODEL` / `LLM_API_KEY` | empty | Primary LLM (`gemini` or `groq`). Set `LLM_TIMEOUT_SECONDS=20` for Gemini |
| `GROQ_PROVIDER` / `GROQ_MODEL` / `GROQ_API_KEY` | empty | Optional failover provider |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | empty | Optional together; seeds admin once on initial migration (≥12 chars) |
| `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` / `VAPID_SUBJECT` | empty | Optional; enables consented Web Push wicket alert subscriptions |

---

## Project Structure

```text
KrikbuzzLive/
├── backend/
│   ├── app/
│   │   ├── main.py, config.py, store.py, scoring.py, simulator.py, publisher.py
│   │   ├── reads.py, realtime.py, accounts.py, identity.py, predictions.py, chat.py, push.py, news.py
│   │   └── ai/           # provider, inference, moderation, commentary, ask, match_tools, summary
│   ├── migrations/       # Alembic v001–v006
│   └── tests/            # unit, integration, phase3–6 suites
├── frontend/
│   ├── app/              # Next.js 16 routes (/leaderboard, /matches/demo, etc.), live WS hook, Light/Dark UI
│   └── public/           # manifest.json, sw.js, icon.png, icon-mark*.png, logo-light.png, news-report.svg
├── contracts/openapi.json
├── docs/screenshots/     # UI screenshots embedded above
├── infrastructure/       # nginx.conf (api_pool + /_api1, /_api2) & verify*.ps1
├── load-tests/           # contract.mjs, baseline.mjs, multi-instance.mjs
└── docker-compose.yml
```

---

## Test Logins

No credentials or privileged accounts are hardcoded in source.

- **Fan account:** Self-register in seconds at **`/signup`** (always assigned role `fan` server-side).
- **Admin account:** Seeded exclusively via `ADMIN_EMAIL` and `ADMIN_PASSWORD` (≥12 chars) in the server's `.env` file on initial migration.

---

## Feature Status

| Feature | Status | Notes |
|---|---|---|
| Auth & server-side RBAC (`fan` / `admin`) | Live | Argon2id + JWT bearer auth; admin-only `/simulate` |
| Always-live simulator & scoring engine | Live | `2.5s` cadence, monotonic `seq`, legal-ball overs, CRR/RRR |
| Native WebSocket fan-out & race-free replay | Live | Dual FastAPI + Redis Pub/Sub + Nginx; `max 65 ms` on AWS |
| Next-over predictions & leaderboard | Live | Lock on first ball, `10`/`3`/`0` scoring, standalone `/leaderboard` |
| Moderated fan chat | Live | Redis 5/10s limiter (`429`), AI moderation (`422` / `503`) |
| Per-ball commentary | Live (opt-in AI) | Immediate factual fallback; continuous AI via `--profile ai` |
| Grounded Ask the Match + Voice | Live | 8 read-only tools, `REPEATABLE READ`, refusals, Web Speech input |
| Real live cricket news | Live | BBC Sport & ESPNcricinfo RSS via `/api/news` (5-min cache) |
| Innings summaries (3 highlights) | Live (factual) | Persisted in `innings_summaries` (`verified_fallback`) |
| Offline PWA scorecard | Live | Caches public shell & last public snapshot only |
| Wicket push notifications | Ready (partial) | Schema, API, SW & UI wired; live sender requires `pywebpush` |

---

## AI Usage Log

- **Runtime AI features:** Gemini (primary) with optional Groq failover for **chat moderation**, **per-ball commentary selection**, and **Ask the Match** intent/tool classification (all grounded in verified DB snapshots; zero arbitrary SQL).
- **Development assistance:** Used AI coding assistance for scaffolding, refactoring, UI iteration, and verification scripts. All core logic, API contracts, migrations, tests, and live AWS deployment checks were reviewed and executed directly against Docker Compose and AWS EC2.

---

## Known Limitations

- **Simulated cricket rules:** Fixed synthetic rosters, simple bowled dismissals, no free hits, byes, leg-byes, DLS, or super overs; ties stand.
- **Sessions:** Bearer tokens stay in memory for up to 30 minutes (refreshing signs out).
- **AI provider latency:** External Gemini calls occasionally time out; chat moderation fails closed (`503`), and continuous commentary runs opt-in via `--profile ai`.
- **Innings summaries:** Currently return verified factual fallback highlights (`status: "verified_fallback"`).
- **Web Push delivery:** Subscription persistence, opt-in UI, service worker handler, and deduplication are wired; sending live notifications requires configuring VAPID keys and a push dispatcher.
