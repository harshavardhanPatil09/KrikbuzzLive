# Phase 6 | Match centre

Local review on 24 December 2026 against fc4d7d1.

## Coverage

- [x] Home and /matches/demo use one live dashboard. At 1000px and above the scorecard and standings sit left of the central score and commentary, with fan tools on the right. Smaller widths use one column, a compact score and jump links.
- [x] Chrome via Playwright at 320, 375, 390, 768 and 1280 by 850. Verified live updates, horizontal width, keyboard scorecard tabs and visible focus, connection status region, feed pause and resume, navigation, Ask with source, injection refusal and AI commentary rendering with a controlled provider.
- [x] At 375px, dispatched offline, aborted a snapshot and observed recovery. At 768px, advanced the browser clock to trigger a stale score, restored live status and loaded labelled earlier innings. Backend tests exercised replay and delayed commentary independently.
- [x] At 390 and 1280px, registered a disposable fan, toggled password visibility, predicted, inspected profile history, exercised chat acceptance, escaping, rejection, service error and quota, signed out, signed in, checked fan navigation and simulated as an authenticated administrator. At 1280px a delayed Ask result rendered after 20 seconds. The UI deadline remains 35 seconds.
- [x] TypeScript, Next production build (six application routes), 33 unit tests, Phase 5 database tests for delayed scoring, replay, leases, failures, tools, historical games and quotas.
- [x] Phase 3 regression passed authentication, server role enforcement, concurrent predictions, settlement and actual buckets, rollover and live rankings.
- [ ] Full Compose environment, physical handset keyboard and spoken screen-reader testing. Chrome's accessibility tree exposed a polite status region and the labelled Ask textbox. At 375 × 360, focus moved from the visible input to the visible Ask button with Tab. This simulates limited space without a physical keyboard.

## Design record

The original team crests and mint scoreboard keep the score prominent on a navy surface. The wicket is decorative. It carries no match information. Native radio controls, semantic tables and tab buttons preserve the existing React stack. No new package dependencies.

All six local SKILL.md files across five toolsets were reviewed.

| Tool | Use and constraints |
| --- | --- |
| Hallmark | Custom app scaffold and visual hierarchy review. Ran theme.mjs scaffold --custom --scope app in a scratch folder. Static sloplint ended with zero failures, reflexes or warnings. Its Puppeteer render failed to launch, so inspected Chrome screenshots separately. |
| Astryx | [Semantic component guidance](https://astryx.atmeta.com/blog/how-astryx-works). CLI build and component Tabs could not fetch matching Core from npm. Used local CSS tokens and accessible controls. |
| 21st | CLI find required sign-in. Generic public search yielded [Tabs, haassiib](https://dev.21st.dev/%40haassiib/components/tabs-roving-focus), [Underline Tabs, cnippet-dev](https://dev.21st.dev/%40cnippet-dev/components/v-tabs-2) and [Leaderboard Table, arihantcodes_1f7b8c4d](https://dev.21st.dev/%40arihantcodes_1f7b8c4d/components/leaderboard-table). Used keyboard, selection and column alignment ideas. No component code imported. Local check reported three informational colour literals in the central token definitions. |
| Hairline Adopt and Create | No existing illustration to adopt. Used the Create kernel and Riffle example for original stumps and a moving bail. Validated the figure, adjusted framing after the first contact sheet and kept the small motion intentional. |
| [Unslop](https://heydamir.design/unslop) by Damir Sokolovsky | Reviewed hierarchy, spacing, contrast, mobile sign-in visibility and score typography. Applied tabular numbers, consistent panel spacing and compact navigation. |

## Reproduce locally

Use installed project dependencies, Chrome, an isolated loopback PostgreSQL server with permission to create databases, and a fresh local JWT secret. Leave live provider keys unset. Run in PowerShell from the project root with DATABASE_URL set to that server. The disposable suite creates and drops its own uniquely named test database.

~~~powershell
Push-Location frontend
node node_modules/typescript/bin/tsc --noEmit --incremental false
node node_modules/next/dist/bin/next build --webpack
$files=(Get-ChildItem app -File -Recurse).FullName
21st.cmd check @files public/wicket.js phase6-check.cjs browser-check.cjs
node "$HOME/.agents/skills/hallmark/scripts/sloplint.mjs" app/style.css --scope app
Pop-Location
Push-Location backend
python -m unittest discover -s tests
$env:PUBLIC_ORIGIN='http://127.0.0.1:3117'
$env:KRIK_PHASE5='1'
$env:KRIK_PHASE6='1'
$env:KRIK_BROWSER='1'
python -u -m tests.run_db
Pop-Location
~~~

The local run used Python 3.11 with available site packages, PostgreSQL 18, Uvicorn on 8517 and the production Next build on 3117 with a test HTTP and WebSocket proxy. Docker Desktop denied API access. Redis was unavailable, so the application used database reconciliation. Browser tests substituted a test quota and controlled model responses. Only the disposable test harness substitutes scrypt when Argon2 is unavailable. No fresh live-provider or Nginx result is claimed. Compose validation (docker compose --profile ai config --quiet) succeeded, but docker info returned a named-pipe permission error. DNS lookup failed for both provider hosts. No live requests with credentials were attempted during this recheck.

An additional run failed during TestClient WebSocket teardown. The replay tests now explicitly close both sockets and wait for the single peer to leave the hub, following the Phase 3 test pattern. Replay passed on rerun.

## Local load recheck, 24 December 2026

Set $env:KRIK_LOAD='1' before the disposable suite above to run node load-tests/baseline.mjs http://127.0.0.1:8517 after Chrome. The test targeted Uvicorn directly with PostgreSQL reconciliation and controlled AI responses. It excludes the Compose proxy and Redis.

| Measurement | Observed |
| --- | --- |
| Clients and interval | 50 over 61.02 seconds, sequences 46 through 69 |
| Received / expected | 1,200 / 1,200 |
| Missing, duplicates, out of order | 0, 0, 0 |
| p50 / p95 / p99 / maximum latency | 199 / 359 / 369 / 371 ms |
| Longest delivery interval | 2,511 ms |
| Replay | 10 clients reconnected after 12 seconds, each replayed at least 4 deliveries |

Both load assertions passed (maximum latency under one second and maximum delivery interval at most three seconds). Phase 3 role, concurrency, rollover, settlement and ranking tests passed after the load test.

## Files

- frontend/app covers page, layout, live, session, login, signup, profile, admin, fans, chat, ask and style. frontend/public/wicket.js contains the interactive figure.
- backend/app/reads.py and predictions.py expose nullable roster indices and actual settled bucket. contracts/openapi.json describes these additions.
- frontend/browser-check.cjs, frontend/phase6-check.cjs and backend/tests/{phase3,phase5,phase5_browser,phase6}.py cover integration and regression.
- README.md and this record document operation and verification.
