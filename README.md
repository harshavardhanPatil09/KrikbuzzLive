# Krikbuzz Live | Phase 1

Simulated T20 matches with a persistent PostgreSQL scoreboard. The Next.js shell shows service readiness. Public match reads and WebSocket delivery are Phase 2 work. The design contract includes future routes. See [verification and remaining checks](docs/11_PHASE1.md).

## Local development with Docker Compose v2

Use Node 24 to generate the local database secret once, or fill in a copy of .env.example with 64 random hexadecimal characters. This PowerShell command refuses to overwrite an existing .env.

```powershell
if (!(Test-Path .env)) {
    $secret = node -p "require('node:crypto').randomBytes(32).toString('hex')"
    if (!$secret) { throw "Secret generation failed" }
    (Get-Content .env.example) -replace '^POSTGRES_PASSWORD=$', "POSTGRES_PASSWORD=$secret" | Set-Content -Encoding ascii .env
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
- ADMIN_EMAIL and ADMIN_PASSWORD are optional together. Supply at least 12 password characters for initial admin seeding. Existing credentials are never replaced. Auth endpoints arrive in Phase 3.
- The migration job runs `alembic upgrade head` and `python -m app.store` from backend. The worker runs `python -m app.simulator`. The API runs `uvicorn app.main:app --host 0.0.0.0 --port 8000` inside its container.
- Each delivery saves a fallback line, pending outbox event and commentary job. No provider keys are needed yet. Pending rows accumulate until later workers exist. Stop the stack when unused.
