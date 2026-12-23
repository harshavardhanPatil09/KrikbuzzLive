param([switch]$LiveProvider)
$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/verify-phase3.ps1"
$history = Invoke-RestMethod 'http://127.0.0.1:8080/api/matches/demo/chat?limit=1'
if ($null -eq $history.hasMore -or $null -eq $history.messages) {
    throw 'Chat history response mismatch'
}
$live = [int]$LiveProvider.IsPresent
docker compose exec -T -e KRIK_CHAT_SUITE=1 -e "KRIK_LIVE_PROVIDER=$live" api python -m tests.run_db
if ($LASTEXITCODE -ne 0) { throw 'Phase 4 chat verification failed' }
if ($LiveProvider) {
    Write-Output 'Phase 4 checks passed including live moderation.'
} else {
    Write-Warning 'Chat and Redis checks passed. M5 still requires -LiveProvider.'
}
