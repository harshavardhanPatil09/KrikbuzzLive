# Phase 7A — Mandatory Verification Report | 25 December 2026

Verified against commit `df4283e` (*Apply Stitch Live Match Centre UI and light/dark mode*) running on the local Docker Compose stack (`http://127.0.0.1:8080`, PostgreSQL 17, Redis 7, Nginx, FastAPI, singleton simulator, ordered outbox publisher, Next.js 16 frontend).

## M1–M7 Traceability & Observed Evidence

| Gate | Requirement | Status | Observed Evidence (25 Dec 2026 unless noted) |
|---|---|---|---|
| **M1** | Auth signup/login, Argon2id, JWT, fan/admin RBAC, protected `/simulate` | **PASS** | `docker compose exec -T api python -m tests.run_db` → `Phase 3 auth, roles, concurrency, settlement, rollover and live rankings passed`. 33/33 unit tests passed. |
| **M2** | Sequenced durable deliveries, exact T20 scoring, restart continuity | **PASS** | `run_db` verified **26 contiguous deliveries** with matching outbox/jobs, healthy gaps `[2.501272, 2.501697, 2.499608] s`, independent restarts at `seq 27` and `28`. Live stack continuously progressed to `seq 11861+`. |
| **M3** | 50-client native WS fan-out < 1s & ordered replay on reconnect | **PASS** | `node load-tests/contract.mjs http://127.0.0.1:8080` passed through `seq 11839`. `node load-tests/baseline.mjs http://127.0.0.1:8080` → **50 clients**, `61.03 s`, `seq 11838–11861`, **1,200/1,200 received**, **0 missing / 0 dupes / 0 out-of-order**, `p50 39 ms`, `p95 61 ms`, `p99 67 ms`, **`maxMs 68 ms`**, `maxGapMs 2,508 ms`, **10/10 reconnects** replayed ≥4 deliveries each. Outbox retry order passed `[1, 1, 2]`. |
| **M4** | Next-over predictions, lock on first ball, 10/3/0 settlement, realtime leaderboard | **PASS** | `run_db` passed concurrent submit, lock on first delivery (incl. illegal), idempotent settlement, terminal partial/void, rollover, and live rankings. |
| **M5** | Moderated fan chat, 5/10s Redis limit (`429`), abuse (`422`), fail-closed (`503`) | **PASS (unit + Phase 4 live)** | All moderation & quota unit tests passed inside `api` (33/33). Real Redis concurrency/expiry and live Gemini English/Hinglish/Marathi moderation verified in Phase 4 (`docs/14_PHASE4.md`). |
| **M6a** | Non-blocking per-ball AI commentary worker, factual fallback, retries | **PASS (deterministic + Phase 5 live)** | `KRIK_PHASE5=1 python -m tests.run_db` passed delayed scoring, WS replay, leases, retries, and fallback provenance. Live Gemini sample verified in Phase 5 (`docs/15_PHASE5.md`). Continuous worker remains opt-in behind `--profile ai`. |
| **M6b** | Grounded Ask the Match, 8 allowlisted tools, refusals, prompt injection | **PASS** | Live `POST /api/matches/demo/ask` for `"Who will win tomorrow?"` returned `tool=refuse` with `asOfSeq=11828`. `KRIK_PHASE5=1 run_db` passed tools, ties, historical games, refusals, and quotas. Live Gemini/Groq samples verified in Phase 5 (`docs/15_PHASE5.md`). |
| **M7** | Responsive Stitch UI, Light/Dark mode, states, keyboard/accessibility | **PARTIAL** | `tsc --noEmit` and Docker `next build --webpack` passed for all 8 routes (`df4283e`). Previous Phase 6 Chrome checks passed at `320/375/390/768/1280px` (`docs/16_PHASE6.md`). **Not re-run in this session:** automated Chrome screenshots of the new Stitch Light/Dark UI (Chrome remote debugging unavailable), physical handset keyboard, and spoken screen-reader audit. |

## Measured 50-Client Realtime Load Report (`baseline.mjs`)

```json
{
  "date": "2026-12-25T14:42:12.205Z",
  "origin": "http://127.0.0.1:8080",
  "clients": 50,
  "seconds": 61.0293978,
  "startExclusive": 11837,
  "end": 11861,
  "expected": 1200,
  "received": 1200,
  "missing": 0,
  "duplicates": 0,
  "outOfOrder": 0,
  "p50": 39,
  "p95": 61,
  "p99": 67,
  "maxMs": 68,
  "maxGapMs": 2508,
  "reconnected": 10,
  "offlineSeconds": 12,
  "replayedAtLeast": 4
}
```

## Exact Commands Run

```powershell
docker compose --profile ai config --quiet
docker compose exec -T api python -m unittest discover -s tests -v
Invoke-RestMethod http://127.0.0.1:8080/api/health
Invoke-RestMethod http://127.0.0.1:8080/api/ready
Invoke-RestMethod http://127.0.0.1:8080/api/matches
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/matches/demo/ask -ContentType 'application/json' -Body '{"question":"Who will win tomorrow?"}'
node load-tests/contract.mjs http://127.0.0.1:8080
node load-tests/baseline.mjs http://127.0.0.1:8080
docker compose exec -T -e KRIK_PHASE5=1 -e KRIK_LIVE_PROVIDER=0 api python -m tests.run_db
docker compose exec -T api python -m tests.run_db
```

## Open Items Before Moving to 7B/7D

1. Inspect the Stitch Light/Dark UI in Chrome at `320 / 375 / 390 / 768 / 1280px` (or enable remote debugging so automated Playwright checks can re-capture screenshots).
2. Confirm whether to add a standalone `/leaderboard` route or document the embedded match-centre leaderboard as intentional.
3. Confirm `LLM_TIMEOUT_SECONDS=20` in local `.env` (Compose default is `6`).
4. Ready to proceed to **Phase 7B**: **G1** (2× FastAPI `api1`/`api2` + Nginx upstream + Redis cross-instance WS test) and **G2** (AI innings summary with 3 verified highlights).
