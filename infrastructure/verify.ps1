# Run from the repository root after configuring .env. Leaves the local stack running.
$ErrorActionPreference = 'Stop'
function Invoke-KrikCompose {
    docker compose @args
    if ($LASTEXITCODE -ne 0) { throw "Compose failed for $args" }
}
Invoke-KrikCompose config --quiet
Invoke-KrikCompose up -d --build
# Compose can retain a proxy with the previous configuration after a rebuild.
Invoke-KrikCompose exec -T proxy nginx -t
Invoke-KrikCompose exec -T proxy nginx -s reload
$origin = 'http://127.0.0.1:8080'
$deadline = (Get-Date).AddMinutes(2)
$ready = $false
$reason = 'No response'
do {
    try {
        $response = Invoke-RestMethod "$origin/api/ready" -TimeoutSec 5
        $ready = $response.status -eq 'ready'
        $reason = "Unexpected readiness status $($response.status)"
    } catch {
        $ready = $false
        $reason = $_.Exception.Message
    }
    if (!$ready) { Start-Sleep -Seconds 2 }
} until ($ready -or (Get-Date) -ge $deadline)
if (!$ready) {
    Write-Warning "GET $origin/api/ready failed. $reason"
    docker compose ps -a
    Write-Output 'Direct API probe inside the API container'
    docker compose exec -T api python -c "import httpx; r=httpx.get('http://127.0.0.1:8000/api/ready',timeout=5); print(r.status_code,r.text)"
    docker compose exec -T redis redis-cli ping
    docker compose exec -T postgres psql -U krik -d krik -c "SELECT id,last_seq,clock_timestamp()-updated_at AS delivery_age FROM matches WHERE id='demo'"
    docker compose logs --no-color --tail 15 proxy api simulator migrate
    throw "Readiness failed. $reason"
}
$health = Invoke-RestMethod "$origin/api/health" -TimeoutSec 5
if ($health.status -ne 'ok' -or @($health.PSObject.Properties).Count -ne 1) { throw 'Health response mismatch' }
Invoke-KrikCompose exec -T api python -m unittest discover -s tests -v
Invoke-KrikCompose exec -T api python -m tests.run_db
Invoke-KrikCompose exec -T frontend npm run check
Invoke-KrikCompose ps -a
Write-Output 'Phase 1 smoke checks passed.'
