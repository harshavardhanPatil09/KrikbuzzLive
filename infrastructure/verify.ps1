# Run from the repository root after configuring .env. Leaves the local stack running.
$ErrorActionPreference = 'Stop'
function Invoke-KrikCompose {
    docker compose @args
    if ($LASTEXITCODE -ne 0) { throw "Compose failed for $args" }
}
Invoke-KrikCompose config --quiet
Invoke-KrikCompose up -d --build
$origin = 'http://127.0.0.1:8080'
$deadline = (Get-Date).AddMinutes(2)
$ready = $false
do {
    try {
        $response = Invoke-RestMethod "$origin/api/ready" -TimeoutSec 5
        $ready = $response.status -eq 'ready'
    } catch { $ready = $false }
    if (!$ready) { Start-Sleep -Seconds 2 }
} until ($ready -or (Get-Date) -ge $deadline)
if (!$ready) { throw 'Readiness failed. Inspect docker compose logs for migrate, api, redis and simulator.' }
$health = Invoke-RestMethod "$origin/api/health" -TimeoutSec 5
if ($health.status -ne 'ok' -or @($health.PSObject.Properties).Count -ne 1) { throw 'Health response mismatch' }
Invoke-KrikCompose exec -T api python -m unittest discover -s tests -v
Invoke-KrikCompose exec -T api python -m tests.run_db
Invoke-KrikCompose exec -T frontend npm run check
Invoke-KrikCompose ps -a
Write-Output 'Phase 1 smoke checks passed.'
