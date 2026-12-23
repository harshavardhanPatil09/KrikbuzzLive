# Phase 2 verification already runs the isolated DB tests, including Phase 3.
$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/verify-phase2.ps1"
$origin = 'http://127.0.0.1:8080/api'
$board = Invoke-RestMethod "$origin/matches/demo/leaderboard"
if (!$board.gameNumber -or !($board.PSObject.Properties.Name -contains 'leaderboard')) {
    throw 'Missing leaderboard response'
}
try {
    Invoke-RestMethod "$origin/auth/me"
    throw 'Anonymous profile request unexpectedly succeeded'
} catch {
    if ([int]$_.Exception.Response.StatusCode -ne 401) { throw }
}
Write-Output 'Phase 3 checks passed.'
