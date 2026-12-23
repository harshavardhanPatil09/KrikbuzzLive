# Phase 1 verification | 22 December 2026

## Requirement traceability

| Gate | Implementation | Observed evidence |
|---|---|---|
| M2 scoring | backend/app/scoring.py | Passed the worked example, strike rotation, legal and illegal balls, chase, tie, all-out, 20 seeded full games and rollover checks |
| M2 persistence | backend/app/store.py, migrations/versions/v001.py | PostgreSQL 18.3 test passed rollback, roster, batter and bowler totals, seed idempotency, game boundary and sequence continuity. 26 deliveries matched outbox payloads and jobs |
| M2 simulator | backend/app/simulator.py | A second writer was refused. Restarted the worker after disposing its pool. Healthy delivery timestamp gaps were 2.500313, 2.519748 and 2.486446 seconds. This is a short cadence sample, not a sustained uptime measurement |
| Health | backend/app/main.py | FastAPI TestClient returned HTTP 200 and exactly {"status":"ok"} |
| Readiness and Compose | docker-compose.yml, infrastructure/ | YAML parsed with seven services. Docker unavailable. Full boot, successful Redis readiness, Nginx routing and optional admin seed remain unverified |
| Frontend scaffold | frontend/app | Production build and type check passed. Chrome showed the disconnected state with no horizontal overflow at 320, 390 and 1280 px. Inspected mobile and desktop screenshots |
| M1, M3-M7, G1-G2, bonus | Later phases | Pending. No load, external provider or deployment claims |

## Execution notes

- Windows PowerShell. Docker CLI missing, WSL access denied, system Python launcher inaccessible. npm ping returned ENOTFOUND and PyPI DNS resolution failed. Offline npm install returned ENOTCACHED. Used cached package tarballs to populate ignored node_modules for verification. No clean registry install or frontend dependency lock verification.
- From backend, Python 3.11 with existing FastAPI packages ran unittest discovery via `unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover('tests'))`. All 11 tests passed. Equivalent command in Compose is `python -m unittest discover -s tests -v`.
- Used an isolated SCRAM-protected localhost PostgreSQL cluster via initdb, pg_ctl and createdb. Python 3.13.12 with SQLAlchemy 2.0.46, Alembic 1.18.3 and psycopg 3.3.2 ran `python -c "import sys,os,runpy;sys.path.insert(0,os.getcwd());runpy.run_path('tests/integration.py',run_name='__main__')"` against a new krik_test database. The script runs Alembic upgrade head. A retry with a missing C:\workspace parent failed before database creation. No existing application database was used.
- From frontend, `node node_modules/typescript/bin/tsc --noEmit` and `node node_modules/next/dist/bin/next build --webpack` passed on Node 24.12.0. Playwright Core 1.62.1 drove Chrome against the local production Next server without an API proxy. No successful readiness state was simulated.
- `infrastructure/verify.ps1` parsed in PowerShell. Run it from the root after configuring .env for the outstanding Compose smoke checks. The target Compose database is PostgreSQL 17, while native tests used 18.3. See README for startup and isolation.

## Assumptions and boundaries

Fixed synthetic rosters, team 1 bats first. Five bowlers rotate in slots 7-11. Wides add one run and no ball faced. No-balls add one plus bat runs and count as faced. Only bat runs rotate strike within an over. Simple bowled dismissals only. No free hits, byes, DLS or super overs. Ties stand. Win identifiers refer to team IDs. Stored JSONB includes the score after each delivery. Normalized game, innings, over and player-stat rows are updated with the match state. A new game starts on the next tick without changing the public ID or resetting seq.

The schema covers Phase 1 data. Later migrations add predictions, leaderboard, chat, summary and provider-specific job fields. The durable event and job tables have no consumers yet.

## Independent process restart check

The second isolated PostgreSQL run repeated the transactional checks, then started two separate Python workers in succession. They committed sequence 27 and 28 respectively. The preceding healthy gaps measured 2.508516, 2.488907 and 2.506670 seconds. Both test servers shut down cleanly.

## Follow-up: full local Compose verification | 23 December 2026

The prior Docker/registry limitation is resolved. Docker Desktop 4.103.0 (Engine 29.10.2, Compose v5.8.1) was started on Windows using its WSL2 Linux backend. Created the ignored local `.env` from `.env.example` with a generated 64-character hexadecimal database password; no optional administrator credentials were configured. `docker compose config --quiet` passed. The first build fetched PostgreSQL 17, Redis 7, Nginx, Python and Node images, installed Python and npm dependencies from their registries, and built the production frontend.

The initial run passed backend unit and database integration tests but failed frontend `npm run check` with TS5033 because the non-root runtime user could not write `/srv/tsconfig.tsbuildinfo`. Changed only the frontend `check` script to `tsc --noEmit --incremental false`, retaining the non-root runtime and the same type check. The complete `./infrastructure/verify.ps1` rerun exited 0 with `Phase 1 smoke checks passed.`

| Gate | Actual result |
|---|---|
| Docker Compose | All six persistent services running; migration exited 0 |
| PostgreSQL / Redis | Both healthy; Redis `PING` returned `PONG` |
| Backend | All 11 unit/API tests passed; isolated integration verified 26 contiguous deliveries with matching outbox/jobs; restarts committed 27 and 28 |
| Simulator sampled cadence | 2.504154 s, 2.503145 s, 2.491802 s; actual live sequence advanced from 65 to 68 over the six-second observation |
| Frontend | Clean npm dependency installation, production build, and non-root TypeScript check passed |
| Nginx | Frontend HTTP 200 at http://127.0.0.1:8080/; Krikbuzz branding present |
| Health / readiness | HTTP success with `{"status":"ok"}` and `{"status":"ready"}` respectively |

Full Phase 1 environment smoke verification is now complete. Optional admin seeding, sustained load, later phases and real AI provider checks were not tested. The local development stack was left running; use `docker compose down` to stop it without deleting the database volume. No commits, pushes, public deployment, or secret disclosure occurred.

## Environment recheck on 23 December 2026

Docker Compose v5.8.1 is installed. The configuration passed docker compose config --quiet. Both Docker engine contexts denied access in this session, leaving full boot, Redis readiness and Nginx verification pending. All 11 unit and HTTP tests passed again with the local Python 3.11 runtime. The frontend passed node node_modules/typescript/bin/tsc --noEmit using cached packages. npm and PyPI DNS lookups failed in the restricted shell.
