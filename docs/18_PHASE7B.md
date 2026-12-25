# Phase 7B — Good-to-Have Verification (G1 & G2) | 25 December 2026

## G1 — Dual FastAPI Instances + Redis Pub/Sub + Nginx

- Added `api2` service to [docker-compose.yml](file:///c:/Users/Lenovo/OneDrive/Documents/ChatGPT/KrikbuzzLive/docker-compose.yml) sharing identical configuration, Redis, PostgreSQL, and `JWT_SECRET` with `api`.
- Updated [nginx.conf](file:///c:/Users/Lenovo/OneDrive/Documents/ChatGPT/KrikbuzzLive/infrastructure/nginx.conf) with `upstream api_pool` (`api:8000` + `api2:8000`) for `/api/` and `/ws`, plus deterministic test routes `/_api1/` and `/_api2/` using `rewrite`.
- Added [multi-instance.mjs](file:///c:/Users/Lenovo/OneDrive/Documents/ChatGPT/KrikbuzzLive/load-tests/multi-instance.mjs) pinning **25 clients to `api1`** and **25 clients to `api2`**, then disconnecting 5 from each and reconnecting them to the **opposite** instance.

### Observed G1 Results (`node load-tests/multi-instance.mjs http://127.0.0.1:8080`)

```json
{
  "date": "2026-12-25T17:36:41.095Z",
  "origin": "http://127.0.0.1:8080",
  "api1Clients": 25,
  "api2Clients": 25,
  "seconds": 32,
  "startExclusive": 12803,
  "end": 12816,
  "expected": 650,
  "received": 650,
  "missing": 0,
  "duplicates": 0,
  "outOfOrder": 0,
  "p50": 31,
  "p95": 50,
  "p99": 51,
  "maxMs": 51,
  "crossInstanceReconnects": 10,
  "offlineSeconds": 10,
  "minReplayedAcrossInstances": 4
}
```

**Status:** **PASS**

## G2 — Verified Three-Highlight Innings Summaries

- Added Alembic migration [v005.py](file:///c:/Users/Lenovo/OneDrive/Documents/ChatGPT/KrikbuzzLive/backend/migrations/versions/v005.py) creating `innings_summaries` (`PK(match_id, game_number, innings_number)`, `jsonb_array_length(highlights) = 3`). Applied cleanly via `migrate` container.
- Added [summary.py](file:///c:/Users/Lenovo/OneDrive/Documents/ChatGPT/KrikbuzzLive/backend/app/ai/summary.py) computing 3 deterministic verified highlights strictly from persisted `balls` in a `REPEATABLE READ` snapshot (team total/overs/CRR/boundaries, top batter, leading bowler). Completed innings are persisted idempotently with an `innings_summary` outbox event.
- Exposed `GET /api/matches/{id}/summary` (optional `gameNumber`, `innings`) in [reads.py](file:///c:/Users/Lenovo/OneDrive/Documents/ChatGPT/KrikbuzzLive/backend/app/reads.py).
- **Status:** **PASS (verified factual fallback)**. Live AI phrasing selection is not yet wired for summaries; responses are truthfully labeled `status: "verified_fallback"`.

### Observed G2 Response (`GET http://127.0.0.1:8080/api/matches/demo/summary`)

```json
{
  "matchId": "demo",
  "gameNumber": 54,
  "innings": 1,
  "status": "verified_fallback",
  "sourceSeq": 12845,
  "highlights": [
    "Innings 1 (in progress): 176/1 in 18.4 overs (CRR 9.43); 13 fours and 8 sixes.",
    "Top batter: Arin with 84 off 49 balls (6 fours, 4 sixes).",
    "Leading bowler: Siddh with 1 wicket(s) for 34 runs in 4.0 overs."
  ],
  "provider": null,
  "model": null
}
```

## Remaining Roadmap
- **Phase 7C (Bonus):** offline PWA scorecard, voice Ask the Match, consented Web Push wicket notifications.
- **Phase 7D (Release):** final README, requirement traceability matrix, architecture diagram update, demo script, and repo cleanup.
