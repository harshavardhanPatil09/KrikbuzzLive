param([switch]$LiveProvider)
$ErrorActionPreference = 'Stop'
docker compose --profile ai config --quiet
if ($LASTEXITCODE) { throw 'Invalid AI worker configuration' }
& "$PSScriptRoot/verify-phase4.ps1" -LiveProvider:$LiveProvider
$live = [int]$LiveProvider.IsPresent
docker compose exec -T -e KRIK_PHASE5=1 -e "KRIK_LIVE_PROVIDER=$live" api python -m tests.run_db
if ($LASTEXITCODE) { throw 'Phase 5 verification failed' }
$body = @{question='Who will win tomorrow?'} | ConvertTo-Json
$result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8080/api/matches/demo/ask' -ContentType 'application/json' -Body $body
if ($result.tool -ne 'refuse' -or $null -eq $result.asOfSeq) { throw 'Unexpected public Ask response' }
if ($LiveProvider) {
    Write-Output 'Phase 5 sample checks passed including live commentary and Ask.'
} else {
    Write-Warning 'Phase 5 deterministic checks passed. Live verification still requires -LiveProvider.'
}
