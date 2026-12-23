# Run from the project root with Docker Compose and Node 24.
$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/verify.ps1"
# A healthy feed alone could be PostgreSQL reconciliation. Check Redis separately.
$subscribers = docker compose exec -T redis redis-cli --raw PUBSUB NUMSUB krik.events
if ($LASTEXITCODE -ne 0 -or [int]$subscribers[-1] -lt 1) {
    throw 'Missing krik.events Redis subscription'
}
$origin = 'http://127.0.0.1:8080'
node load-tests/contract.mjs $origin
if ($LASTEXITCODE -ne 0) { throw 'REST and native replay checks failed' }
node load-tests/baseline.mjs $origin
if ($LASTEXITCODE -ne 0) { throw '50-client check failed' }
$query = "SELECT count(*) FROM outbox_events WHERE match_id='demo' AND event_type='ball' AND published_at > now() - interval '10 seconds'"
$count = docker compose exec -T postgres psql -U krik -d krik -Atc $query
if ($LASTEXITCODE -ne 0 -or [int]$count -lt 1) { throw 'No recent confirmed publication' }
Write-Output 'Phase 2 checks passed.'
