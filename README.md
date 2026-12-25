# Krikbuzz Live | Phase 6

The public T20 scoreboard is available at / and /matches/demo. It shows a simulated match, the most recent deliveries and connection state. It uses committed score snapshots, native WebSockets and an ordered replay cursor. See [Phase 1 evidence](docs/11_PHASE1.md) and [Phase 2 verification](docs/12_PHASE2.md).

## Phase 6 match centre

Open [the local match centre](http://localhost:8080/matches/demo) after starting Compose. The mobile panel links jump to commentary, scorecard, predictions, rankings, chat and Ask. On desktop the same match fills three columns. Pause commentary to read older deliveries while the score continues to update.

Use /signup or /login for fan features. Session tokens stay in memory during client navigation. Reloading requires signing in again. See /profile for picks and accuracy. The /admin page checks the signed-in role with the server before showing simulator controls. See [Phase 6 verification](docs/16_PHASE6.md) for the test setup and limitations.

## Phase 5 commentary and Ask the Match

From the repository root, run `docker compose --profile ai up -d --build` to start the full match centre with continuous commentary. Standard Compose startup leaves the commentary worker off. Ask is available in both modes. Keep provider settings in the ignored .env. Configure Gemini with LLM_PROVIDER, LLM_MODEL and LLM_API_KEY. For optional failover set GROQ_PROVIDER=groq, GROQ_MODEL and GROQ_API_KEY.

The worker uses provider quota for new deliveries and pending jobs from older games. At a 2.5-second interval the simulator adds about 24 jobs per minute. Check provider limits before enabling it. Pause inference with `docker compose --profile ai stop commentary`. Stop the whole stack with `docker compose --profile ai stop`.

Open /matches/demo and try “Who is the top scorer?”, “Last completed over”, “Game 1 innings 1 score” or “Last five deliveries”. Answers include the game and source sequence. The API can answer supported questions directly when providers are unavailable. Each delivery starts with a factual fallback and updates in place when verified commentary arrives.

Run `./infrastructure/verify-phase5.ps1 -LiveProvider` for prior regression checks and a small live sample in a disposable database. Omit the switch for deterministic tests. See [Phase 5 verification](docs/15_PHASE5.md) for coverage, limits and pending checks.

## Phase 4 moderated fan chat

Guests can read chat. Sign in to post at /matches/demo. The API requires Redis and a working moderation provider for posting. Abuse returns 422. Unavailable moderation or quota storage returns 503 and leaves the message unpublished.

Set LLM_PROVIDER (groq or gemini), LLM_MODEL and LLM_API_KEY in the ignored .env file. Use a model that supports JSON responses. Keep keys server-side. Defaults are a 6-second timeout, 4 concurrent calls and 60 requests per minute per feature per API process. Adjust these to your provider limits. Rebuild with docker compose up -d --build to apply settings and migration 003.

Run ./infrastructure/verify-phase4.ps1 for Docker and Redis checks. Add -LiveProvider to include two synthetic requests to the configured provider. See [Phase 4 verification](docs/14_PHASE4.md) for local results and pending checks.

## Phase 3 accounts and predictions

Fans can register or sign in on the scoreboard. Sessions use a bearer token held in memory for up to 30 minutes. Refreshing or signing out clears it. The public feed stays available. Only admins can POST to /api/matches/demo/simulate. Admin accounts can only be seeded with server environment credentials.

Send one POST to /api/matches/demo/predictions with innings, over and bucket (0-5, 6-10 or 11+). Use the predictionWindow from the snapshot or latest ball. The optional X-Game-Number header rejects stale games. The first delivery including a wide or no-ball closes the window. Points are 10 for exact, 3 for adjacent and 0 otherwise. Partial overs settle, unused overs are void. The leaderboard ranks by points, correct picks and user ID. Read personal history from /api/matches/demo/predictions/me and profile from /api/auth/me using the bearer token.

For an existing installation add a separate JWT_SECRET to your ignored .env before starting Compose. New installs can use the same command after creating .env below. Run ./infrastructure/verify-phase3.ps1 to check migrations, authentication, prediction races and Phase 2 regression tests. See [Phase 3 verification](docs/13_PHASE3.md).

## Phase 2 checks

After Compose starts, use Node 24 from the project root. The first script compares REST history with native replay. The second opens 50 sockets for 61 seconds and disconnects 10 for 12 seconds before checking recovery. Run locally with the server and client clocks aligned.

```powershell
node load-tests/contract.mjs http://127.0.0.1:8080
node load-tests/baseline.mjs http://127.0.0.1:8080
docker compose logs --tail 20 publisher api
```

- GET /api/matches lists matches. GET /api/matches/demo returns a consistent snapshot with lastSeq and up to 12 recentBalls. The server returns the next open prediction window or null.
- GET /api/matches/demo/scorecard returns batting and bowling arrays for the current innings as of asOfSeq. GET /api/matches/demo/balls?since=0 streams the full JSON envelope through the captured cursor.
- /ws?matchId=demo&since=N sends all later balls in order, then a heartbeat with lastSeq. Only ball events advance the cursor. Invalid cursors receive an error and close 1008. On overflow reconnect from the last applied ball.
- PUBLIC_ORIGIN permits comma-separated exact browser origins, defaulting to localhost and 127.0.0.1 on port 8080 in Compose. Native non-browser clients may omit Origin.
- The publisher sends committed outbox events to Redis in order. A shared reader per API instance obtains canonical deliveries from PostgreSQL when notified and reconciles every 350 ms while viewers are connected. Redis outages can leave readiness unavailable while the score feed recovers through PostgreSQL.

## Local development with Docker Compose v2

Use Node 24 to generate the local database secret once, or fill in a copy of .env.example with 64 random hexadecimal characters. This PowerShell command refuses to overwrite an existing .env.

```powershell
if (!(Test-Path .env)) {
    $secret = node -p "require('node:crypto').randomBytes(32).toString('hex')"
    if (!$secret) { throw "Secret generation failed" }
    (Get-Content .env.example) -replace '^POSTGRES_PASSWORD=$', "POSTGRES_PASSWORD=$secret" | Set-Content -Encoding ascii .env
}
if (!(Select-String -Path .env -Pattern '^JWT_SECRET=.+' -Quiet)) {
    $key = node -p "require('node:crypto').randomBytes(32).toString('hex')"
    if (!$key) { throw "Key generation failed" }
    Add-Content .env "`nJWT_SECRET=$key"
}
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
docker compose logs --tail 10 simulator
curl.exe -fsS http://127.0.0.1:8080/api/health
curl.exe -fsS http://127.0.0.1:8080/api/ready
```

For a combined startup and verification run after configuring .env, use `./infrastructure/verify.ps1` in PowerShell. Open http://127.0.0.1:8080 after startup. The migration container should exit successfully. Health returns exactly `{"status":"ok"}`. Readiness returns 200 with `{"status":"ready"}` only when PostgreSQL has a delivery from the last three seconds and Redis responds, otherwise 503 with `{"status":"unavailable"}`. Inspect progression with the query below. Stop with `docker compose down` to retain the database volume. Back up the volume before future migrations. Version 001 refuses destructive rollback, so restore the pre-migration backup if needed.

```powershell
docker compose exec postgres psql -U krik -d krik -c "SELECT seq, occurred_at, payload->'score' FROM balls ORDER BY seq DESC LIMIT 5"
docker compose exec api python -m unittest discover -s tests -v
docker compose exec api python -m tests.run_db
docker compose exec frontend npm run check
```

The integration runner creates a uniquely named temporary database on the local development server, tests it, then drops only that database. Use a development role with CREATEDB. Never run against production. For manual testing from backend with a fresh, isolated DATABASE_URL ending in _test, run `python -m tests.integration`.

## Configuration and lifecycle

- Compose builds DATABASE_URL (postgresql+psycopg) from POSTGRES_PASSWORD and sets REDIS_URL for the internal Redis service. Keep the password associated with its volume. Changing the file does not rotate an existing database password.
- BALL_INTERVAL_SECONDS defaults to 2.5 and must be positive and below 3. Use the default for testing. The simulator holds a session advisory lock, locks the demo row per transaction, and uses monotonic scheduling. Compose restarts the worker if its session fails.
- ADMIN_EMAIL and ADMIN_PASSWORD are optional together. Supply at least 12 password characters for initial admin seeding. Existing credentials are never replaced. Fans can register through the match page.
- The migration job runs `alembic upgrade head` and `python -m app.store` from backend. The worker runs `python -m app.simulator`. The API runs `uvicorn app.main:app --host 0.0.0.0 --port 8000` inside its container.
- Each delivery saves a fallback line, pending outbox event and commentary job. Scoring works without provider keys. The publisher handles the outbox. Jobs remain pending while the commentary worker is disabled or unconfigured. Stop the stack when unused.


## Reading order
| File | Purpose |
|---|---|
| AGENTS.md | Persistent agent operating rules / definition of done |
| MASTER_BUILD_PROMPT.md | Copy-ready initial implementation instruction |
| docs/01_REQUIREMENTS.md | Competition brief, priorities, explicit design decisions |
| docs/02_ARCHITECTURE.md | System and runtime design, persistence and recovery |
| docs/03_CRICKET_ENGINE.md | Deterministic score rules, simulation lifecycle, predictions |
| docs/04_DATABASE.md | Logical schema, constraints, indexes and transactions |
| docs/05_API_REALTIME.md | HTTP and WS protocols, errors, replay and auth |
| contracts/openapi.json | Machine-readable HTTP contract, proposed extensions noted in description |
| docs/06_AI_AND_SECURITY.md | AI grounding, moderation, commentary and threat controls |
| docs/07_FRONTEND_UX.md | Pages, state, responsive design and accessibility |
| docs/08_IMPLEMENTATION_PLAN.md | Repo structure, milestones, deployment and operations |
| docs/09_TEST_AND_ACCEPTANCE.md | Test cases, evaluation mapping, evidence, demo |
| docs/10_DECISIONS_AND_RISKS.md | Assumptions, risks, open decisions and scale walkthrough |

## Authority and scope
The competition brief is authoritative; selected implementation defaults are clearly labeled. No external live cricket API is required. Demo data represents simulated matches, not actual match results. No specific platform, LLM model or hosting plan is assumed available. All latency and coverage thresholds in this package are targets until measured.
