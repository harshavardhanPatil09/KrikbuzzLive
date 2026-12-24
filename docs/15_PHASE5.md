# Phase 5 verification · 24 December 2026

## M6a · Per-delivery commentary

- [x] Scoring writes a factual fallback, ball, outbox event and unique job in one transaction. The separate worker uses SKIP LOCKED, a 90-second lease, attempt fencing and four bounded attempts. Every sixth claim gives priority to old jobs.
- [x] The model selects a single sentence from alternatives derived from that delivery. Only an exact candidate and matching sequence can become AI commentary. Invalid or unavailable responses try the configured backup. An exhausted job retains the fallback and records failure.
- [x] The final status, provider and model, updated delivery and commentary outbox event commit together. The event references the original ball sequence and never advances the ball cursor. The browser restores recent lines after reconnect. Older lines are available through the balls API.
- [x] Controlled tests covered delayed inference concurrent with scoring, malformed responses, expired leases, retry exhaustion, fallback provenance, ordered replay and independent WebSocket updates.
- [x] Live two-delivery provider sample and complete Docker regression passed.

## M6b · Ask the Match

- [x] Public POST /api/matches/demo/ask accepts a question of 1–500 characters. Anonymous and authenticated requests share a 30-attempt per peer minute limit. Bearer requests also have a 10-attempt per account minute limit. Peers behind one proxy may share the address bucket. Forwarded headers supplied by callers cannot select the bucket.
- [x] A bounded English vocabulary and typed tool classification restrict which facts can be retrieved. Game, innings, over, player and recent delivery count are validated locally. Recent queries accept at most 12 deliveries. An unsupported request receives a refusal. Provider outages permit deterministic lookup for recognized questions. The combined classification deadline is 28 seconds.
- [x] Fixed queries run in a read-only repeatable-read snapshot. The response includes the game, match sequence at lookup, tool and classification source. The server renders facts from the database. Unqualified leaders cover the selected game. Score and over queries default to its latest innings. The last completed over excludes an over in progress.
- [x] Tests cover ties, empty data, historical games, player stats, innings, overs, boundaries, chase, refusals, malformed tools, timeouts, rate limits and prompt injection.
- [x] Live classification and comparison with known test scores passed.

## Reproduction and evidence

From backend with dependencies installed, run `python -m unittest discover -s tests -v`. All 33 tests passed. From frontend, `node node_modules/typescript/bin/tsc --noEmit --incremental false` and `node node_modules/next/dist/bin/next build --webpack` passed. Rebuild before browser verification. A stale build failed the 21-second delay scenario. The fresh build passed.

The local integration run used a loopback PostgreSQL 18 test server, FastAPI, Uvicorn, the simulator, the commentary worker, controlled HTTP model responses and database reconciliation without Redis. It used a temporary database created by tests.run_db. Set DATABASE_URL to a local development server with database creation privileges, REDIS_URL to a loopback Redis URL, a temporary JWT_SECRET and PUBLIC_ORIGIN to http://127.0.0.1:3117. Leave KRIK_LIVE_PROVIDER unset. From backend run the following in PowerShell with Chrome, Node and the built frontend available.

```powershell
$env:KRIK_PHASE5 = '1'
$env:KRIK_BROWSER = '1'
$env:KRIK_LOAD = '1'
python -m tests.run_db
```

Chrome checks passed at 320, 390 and 1280 pixels for Ask, refusal, visible commentary and horizontal fit. The browser delay test used an intercepted response. The API timeout test used a deliberately stalled classifier.

With the worker active, the harness ran `node load-tests/baseline.mjs http://127.0.0.1:8517` from the root. Over 61.03 seconds, 50 clients received all 1,200 expected ball frames (sequences 36–59). There were zero missing, duplicate or out-of-order deliveries. Latency was 208 ms median, 361 ms p95, 381 ms p99 and 383 ms maximum. The longest delivery gap was 2,519 ms. Ten clients disconnected for 12 seconds and replayed at least five deliveries each. This measures the ball stream, not provider throughput. The suite exited successfully and the isolated server stopped.

From the root, `docker compose --profile ai config --quiet` passed. An initial coding-agent run of `./infrastructure/verify-phase5.ps1 -LiveProvider` stopped at Compose startup because Docker Desktop denied engine access. Both provider hostnames also failed DNS resolution in this session. On a Docker-enabled host the script reruns Phases 1–4 and exercises the Phase 5 worker logic and Ask through a scratch database. Live mode uses provider quota for moderation, two commentary selections and two questions, with possible backup calls. It does not start continuous inference. To run the long-lived worker separately use `docker compose --profile ai up -d --build` and monitor outstanding jobs and account quotas.

## Final Docker and live-provider verification

On 24 December 2026, the updated checkout passed `./infrastructure/verify-phase5.ps1 -LiveProvider` with exit code 0. All 33 unit tests, Phase 1–4 checks including live moderation, and Phase 5 integration and live provider samples passed. PostgreSQL and Redis were healthy. All 1,200 expected ball deliveries reached 50 clients: zero missing, duplicate or out-of-order, P95 64 ms, maximum 72 ms, maximum gap 2,504 ms; 10 clients reconnected and replayed at least five deliveries. Two real Gemini commentary lines and grounded Ask answers for the top scorer and score (4/1) were verified against the disposable database. A separate real Groq request returned five actual recorded deliveries from the updated app. The UI deadline is 35 seconds and the server classification deadline is 28 seconds; a deliberately delayed real Chrome answer appeared at 21.54 seconds while live scoring continued. Continuous AI commentary remains opt-in to protect API quotas.
