# Phase 2 | 23 December 2026

## Scope and checks

- M3 uses one shared reader for demo. Redis notifications wake the reader. A 350 ms database check covers lost notifications, including the final event before a disconnect. Each connection registers before reading the database boundary, replays history in batches of 256 and drains its own ordered queue. A 128-frame queue limit or send timeout closes that socket so the viewer can resume.
- M2 remains the source of all scoring. No simulation changes, manual actions or prediction writes are exposed here. M7 has an initial mobile viewer, with full UX still planned for Phase 6.
- Local environment used PostgreSQL 18.3 in an isolated cluster, SQLAlchemy, FastAPI with Uvicorn, one separate simulator thread using the production scoring transaction, and Node 24.12.0. No public traffic. Docker engine access was denied. The available Python environment lacked Redis, so these runs measure database reconciliation. Real Redis fan-out and Nginx remain unverified for Phase 2.
- Commands from backend: `python -m unittest discover -s tests -v` passed 15 tests, including cursor policy, overlapping replay, gap detection, missed notifications and bounded queues. The HTTP test emitted a Starlette deprecation warning. `python -m tests.live_local` requires a fresh local PostgreSQL DATABASE_URL ending in _test and REDIS_URL. It writes synthetic test history into that database. The outbox retry check uses a test-only transport to simulate a lost acknowledgement and observed [1, 1, 2]. The script starts the simulator and API together, runs the Node scripts below and shuts them down. A first attempt with separate isolated shells could not connect to the API.
- From frontend, `node node_modules/next/dist/bin/next build --webpack` built / and /matches/demo. An intermediate rebuild failed with EPERM on a generated .next directory. Moving the old generated output aside allowed the build to complete. Set KRIK_TEST_SUITE=1 before the local Python suite to additionally run `node browser-check.cjs` against that build using installed Chrome and a loopback test proxy.
- From the repository root, `docker compose config --quiet` passed. For full stack verification on a host with Docker access and Node 24, run `./infrastructure/verify-phase2.ps1` with a configured .env. This script also checks subscriber count and recent publisher activity. No claims of multi-instance performance.

## Single API baseline

`node load-tests/contract.mjs http://127.0.0.1:8517` matched full REST history and native replay through seq 261 across a game boundary. It checked required fields, snapshot consistency, scorecard shape and invalid REST queries.

`node load-tests/baseline.mjs http://127.0.0.1:8517` measures from persisted occurredAt just before commit to client receipt using the same host clock. Live latency covers a common interval after all clients have joined. Ten connections then disconnect for 12 seconds and resume from their last contiguous seq. Historical replay is checked separately.


### Observed results

23 December 2026, 13:40:46 UTC. One API, Redis unavailable, direct loopback. Live window 61.095 s, sequences 262–285 inclusive. Maximum delivery gap 2,513 ms.

| Metric | Observed |
|---|---:|
| Clients | 50 |
| Deliveries per client | 24 |
| Expected / received | 1,200 / 1,200 |
| Missing / duplicate / out of order | 0 / 0 / 0 |
| p50 / p95 / p99 | 198 / 370 / 384 ms |
| Maximum latency | 399 ms |
| Reconnects | 10 of 10 |
| Minimum catch-up per reconnected client | 5 deliveries |

The native single-instance baseline met the sub-second target in this run. The live browser test observed changing feed rows and no horizontal overflow at 320, 390 and 1280 px. The test proxy forwarded to the real API. Inspected the 320 and 1280 px screenshots. The suite exited 0. This does not demonstrate Redis delivery, multi-instance behavior or a deployment.
