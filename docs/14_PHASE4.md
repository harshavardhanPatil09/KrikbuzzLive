# Phase 4 verification · 23 December 2026

M5 remains open until real Redis and provider checks pass.

## Chat contract

GET /api/matches/demo/chat is public. It returns approved messages oldest first, with hasMore. The default page contains the most recent 50 messages. Use limit from 1 to 100 and either before or after with an exclusive decimal chat ID. After starts at 0 for full replay. The browser keeps up to 300 messages, merges by ID and catches up after reconnect.

POST to the same path requires a bearer token and a JSON text field of 1–300 characters. Redis server time and one Lua operation enforce five attempts per user across matches per rolling ten seconds. Failed moderation counts. The sixth attempt returns 429 and Retry-After in seconds.

Obvious abuse can be rejected locally. Only a verified safe AI verdict permits a write. Moderation runs outside database transactions and sends only the normalized message with the classification prompt. The API records the model and provider for approved messages. Migration 003 adds match-specific chat counters and messages. Each approved message and its outbox event commit together. The native socket delivers type chat with matchId and message. Ball seq remains independent. Redis notifications and periodic PostgreSQL reads wake delivery.

## Evidence

- [x] From backend, `python -m unittest discover -s tests -v` passed 22 tests including structured Groq and Gemini transport fixtures, malformed results, timeout and log redaction.
- [x] From frontend, `node node_modules/typescript/bin/tsc --noEmit --incremental false` and `node node_modules/next/dist/bin/next build --webpack` passed.
- [x] From backend, `python -m tests.chat_local` ran migrations in a disposable PostgreSQL 18 database. It requires a loopback DATABASE_URL ending in _test with database creation rights, local REDIS_URL, backend dependencies, a built frontend and browser tooling. It creates and drops its own scratch database. It uses a test quota, controlled HTTP provider responses and a signup hashing fixture for browser tests.
- [x] API checks covered anonymous 401, two socket recipients, ordered replay and reconnect, 422, 503, no rejected rows or outbox entries and five accepted out of six concurrent attempts. Browser checks at 320, 390 and 1280 pixels exercised sending, escaped markup, rejection, provider failure, cooldown and reload.
- [x] The same runner invoked `node load-tests/baseline.mjs http://127.0.0.1:8517` against local Uvicorn and simulator after browser checks. In 61.03 seconds 50 clients received 1,250 of 1,250 ball events with zero missing, duplicate or out-of-order deliveries. Median 218 ms, p95 342 ms, maximum 361 ms. Maximum delivery interval 2,519 ms. Ten clients reconnected after 12 seconds and replayed at least five events each. This measured ball delivery with database reconciliation, without concurrent chat traffic.
- [x] `docker compose config --quiet` and PowerShell syntax validation passed.
- [ ] Docker engine access was denied. Run `./infrastructure/verify-phase4.ps1` for prior gates, proxy history and real Redis concurrency and expiry in an isolated key namespace.
- [ ] No live model or key was available. With local settings configured, run `./infrastructure/verify-phase4.ps1 -LiveProvider` for all checks plus two synthetic moderation requests through the authenticated route in a scratch database. This consumes provider quota. Require 201 for cricket praise and 422 for targeted abuse. Record the provider, model and outcome without credentials.

The scripts leave the development stack running. No commentary worker or match assistant was added.

## Follow-up: host verification | 23 December 2026

The full host verification passed Phases 1-3 and the real Redis/chat checks; the first live Gemini attempt lacked a key, then the next accepted safe content and rejected targeted abuse but failed a fixed history-size assertion. The Redis expiry test had added another approved fixture. Corrected the test to require preserved prior history plus exactly one newly approved message. Two isolated retries at the default six-second timeout encountered provider timeouts and correctly failed closed. A subsequent isolated Docker run with LLM_TIMEOUT_SECONDS=20 passed the real Redis, chat delivery/replay and live Gemini moderation checks. The ignored local .env was updated to 20 seconds; API recreated and readiness and chat history verified. No provider credentials were committed or logged.

## Additional live dashboard tests

The authenticated demo fan submitted safe and abusive messages while Chrome viewed the live match. A first six-case run had two timeouts on one Hinglish message; a later five-case run passed all cases including Hinglish, and Chrome displayed both accepted messages. A ten-case run passed nine immediately (public history, authorization, conflicting cursors, invalid page size, unknown match, empty and oversized text, Marathi praise, and harassment rejection); constructive cricket criticism timed out once, then passed on retry. Both approved messages appeared in Chrome. No rejected abuse was stored. Intermittent Gemini latency remains a known reliability limitation; the API fails closed on timeout.
