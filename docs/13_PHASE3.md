# Phase 3 verification | 23 December 2026

## Local evidence

- M1. Signup, duplicate email, rejected client roles, login, profile, invalid credentials, altered and expired JWTs, 401 for anonymous simulation, 403 for a fan and a successful administrator delivery passed in the disposable database.
- M4. Two concurrent picks yielded one 201 and one 409. A submission blocked behind a scoring transaction returned 409 after the opening no-ball committed. A wide also closed the window. Verified extra runs, adjacent scoring, retry safety, terminal partial settlement, voiding an unused over, previous-game rankings, live WebSocket leaderboard and cross-game uniqueness.
- From backend, python -m unittest discover -s tests passed 17 tests. python -m tests.run_db ran on an isolated PostgreSQL 18 cluster. An initial test failed on WebSocket teardown. The test now waits for disconnection. Subsequent runs passed, including the contention test.
- The local Python 3.11 environment lacked argon2-cffi. The isolated test run temporarily delegated Argon2id hashing and verification to cryptography in Python 3.13. This adapter is excluded from the application and final test suite. Production and Compose use argon2-cffi. JWT verification used PyJWT. Redis was unavailable and the feed used PostgreSQL reconciliation.
- Frontend passed node node_modules/typescript/bin/tsc --noEmit --incremental false and node node_modules/next/dist/bin/next build --webpack. With the test API, simulator and production frontend build, KRIK_FAN_TEST=1 node browser-check.cjs registered accounts and saved predictions in Chrome at 320, 390 and 1280 pixels. Use this option only with an isolated test database. The temporary API and worker were stopped.

## Remaining

Docker Compose config validation passed. This session cannot reach the Docker engine. Run ./infrastructure/verify-phase3.ps1 on the Docker host for production dependency verification, Redis and Nginx regression checks and the load harness. The local admin credentials are untouched. The rate limiter uses shared PostgreSQL counters per email and peer. Behind Nginx the peer limit can be shared across multiple users. Frontend sessions are in memory and expire after 30 minutes.

## Follow-up: full Compose verification | 23 December 2026

The host terminal completed infrastructure/verify-phase3.ps1 successfully, including Phase 1 and Phase 2 regression checks. PostgreSQL and Redis were healthy, migration exited 0, and REST and native WebSocket replay matched through sequence 1907. The 50-client run received 1,250 delivery receipts with no missing, duplicate or out-of-order events; p50 33 ms, p95 59 ms, p99 63 ms, maximum 69 ms. All 10 disconnected clients recovered after 12 seconds, replaying at least 5 deliveries. Terminal ended with Phase 2 checks passed and Phase 3 checks passed.
