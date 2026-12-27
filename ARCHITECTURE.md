# Krikbuzz Live — Architecture

## System Overview

```mermaid
flowchart LR
  UI["Next.js 16 / TypeScript PWA"] <-->|"HTTPS + native WSS"| CADDY["Caddy (Auto TLS)"]
  CADDY <--> LB["Nginx Reverse Proxy (:8080)"]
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
  API1 --> NEWS["BBC Sport & ESPNcricinfo RSS"]
  API2 --> NEWS
```

### Runtime Components
| Service | Responsibility | Replicas |
|---|---|---:|
| `postgres` | Authoritative durable storage (matches, deliveries, stats, predictions, chat, summaries, push subscriptions, outbox, AI jobs) | 1 |
| `redis` | Pub/Sub wakeup notifications and atomic Lua rolling-window chat rate limiting (5 attempts / 10s per user) | 1 |
| `migrate` | One-shot Alembic migrations (`v001–v006`) + idempotent `demo` seed | 1 (job) |
| `simulator` | Generates one delivery every `2.5s` under a PostgreSQL advisory lock (`92002`) | 1 |
| `publisher` | Reads unpublished `outbox_events` in ascending order and publishes to Redis | 1 |
| `api`, `api2` | FastAPI REST + native WebSocket hubs (`/ws?matchId=demo&since=N`) | 2 |
| `commentary` | Optional async AI commentary worker (`--profile ai`, `SKIP LOCKED` + lease fencing) | 0–1 |
| `frontend` | Next.js 16 mobile-first PWA (Light/Dark modes, offline scorecard, Voice Ask) | 1 |
| `proxy` | Nginx balancing `/api/` and `/ws` across `api` and `api2` with WebSocket upgrade headers | 1 |

---

## Data Model (PostgreSQL, Alembic `v001–v006`)

| Migration | Tables / Purpose |
|---|---|
| `v001` | `users`, `teams`, `players`, `matches` (`last_seq` cursor), `games`, `game_roster`, `innings`, `overs`, `balls` (`UNIQUE(match_id, seq)`), `batting_stats`, `bowling_stats`, `outbox_events`, `ai_jobs` |
| `v002` | `predictions` (`UNIQUE(user_id, over_id)`, `CHECK bucket IN ('0-5','6-10','11+')`), `leaderboard_entries`, `auth_limits` |
| `v003` | `chat_messages` (approved messages only), match-specific chat indexes |
| `v004` | AI provenance columns (`provider`, `model`, `last_error_redacted`), `commentary_once` unique outbox index, `game_balls` index |
| `v005` | `innings_summaries` (3 verified highlights per completed innings, `PK(match_id, game_number, innings_number)`) |
| `v006` | `push_subscriptions` (consented Web Push endpoints, `last_wicket_seq` deduplication) |

### Transactional Delivery Path
1. Simulator acquires advisory lock + row lock on `matches` (`id='demo'`).
2. Computes deterministic scoring outcome (runs, wickets, legal-ball overs, CRR/RRR, strike/bowler rotation, game rollover).
3. Allocates `seq = matches.last_seq + 1` inside the transaction (never via gapping DB sequences; never resets across games).
4. Atomically locks/settles due predictions, updates `leaderboard_entries`, writes `balls`, `outbox_events`, and `ai_jobs`, then commits before any external I/O.

---

## Realtime Fan-Out & Race-Free Replay

- **Join protocol:** On `WS /ws?matchId=demo&since=N`, the hub registers the client's bounded queue *before* reading PostgreSQL high-water mark `H`.
- **Replay before live:** Streams committed deliveries `N < seq <= H` in ascending order in batches of 256, then atomically drains buffered events `seq > H`.
- **Safety:** Duplicates are ignored; gaps trigger DB recovery; slow clients hit a bounded 128-frame queue and disconnect to resume cleanly from their last applied `seq`.
- **Redis resilience:** Redis Pub/Sub wakes hubs immediately; a periodic 350 ms PostgreSQL reconciliation loop repairs any dropped notification so `seq` order is never lost.

---

## AI Guardrails & Security

- **Commentary (non-blocking):** Every delivery commits immediately with a factual fallback line (`commentarySource: "fallback"`). The async worker (`SKIP LOCKED`, 90s lease, max 4 attempts) asks the LLM to select verbatim from pre-verified candidate lines derived strictly from that delivery. Invalid/unavailable responses keep the fallback truthfully labeled.
- **Ask the Match (grounded):** The LLM never executes SQL or calculates numbers. It maps questions to **8 allowlisted read-only parameterized tools** (`get_match_score`, `get_top_scorer`, `get_top_bowler`, `get_player_stats`, `get_over_summary`, `get_boundaries`, `get_chase_status`, `get_last_deliveries`) executed in a `REPEATABLE READ` snapshot with `asOfSeq`. Unsupported/future questions return an explicit refusal.
- **Chat moderation:** Redis Lua enforces **5 attempts / rolling 10 seconds** per user (`429` + `Retry-After`) *before* inference. Moderation runs outside DB transactions; abuse returns `422` (never stored or broadcast); provider outages fail closed (`503`).
- **Auth & RBAC:** Argon2id password hashes, JWT (`exp`, `sub`, `iss`, `aud`), role enforced strictly server-side (`fan` / `admin`); signup rejects role escalation.

---

## Key Trade-Offs & Scaling to 100,000 Fans

| Decision / Trade-Off | Rationale |
|---|---|
| **PostgreSQL over Redis-only** | Guarantees durable `seq` continuity, atomic prediction locking, and crash-safe replay at minor write latency cost. |
| **In-memory JWT bearer tokens** | Simple CSRF-free contract aligned with `/api/auth/*`; trade-off is signing in again after page reload. |
| **Single `simulator` writer** | Eliminates score corruption and double `seq` allocation via advisory + row locks. |
| **Opt-in `--profile ai` commentary** | Protects external LLM quotas during development while keeping fallback commentary instant and honest. |
| **What breaks first at 100k fans** | Open WebSocket memory, outbound network egress (~33 MB/s raw ball JSON before chat/overhead), reconnect storms, and chat volume — *not* simulator CPU. Mitigate by horizontally sharding WS gateways behind Redis Pub/Sub, bounded client queues, jittered exponential reconnect backoff, cached read snapshots, and per-user chat quotas. |

---

## Measured Production Verification (AWS EC2, `ap-south-1`, 27 Dec 2026)

| Check | Origin | Result |
|---|---|---|
| `load-tests/contract.mjs` | `https://13.233.201.244.sslip.io` | REST & native WSS replay matched through `seq 114` |
| `load-tests/baseline.mjs` | `https://13.233.201.244.sslip.io` | **50 clients**, `61.17s`, **1,200/1,200 received**, `0` missing/dupes/OOO, `p50 29 ms`, `p95 57 ms`, **`max 65 ms`**, `maxGapMs 2,505 ms`, **10/10 reconnects** (≥5 replayed each) |
