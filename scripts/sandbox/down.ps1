# Stop the sandbox server and the Compose Postgres service. The database volume is kept.
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$pidFile = Join-Path $Root ".sandbox/server.pid"
if (Test-Path $pidFile) {
    $serverPid = Get-Content $pidFile | Select-Object -First 1
    if ($serverPid) {
        Stop-Process -Id $serverPid -Force -ErrorAction SilentlyContinue
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

if (Get-Command docker -ErrorAction SilentlyContinue) {
    docker compose -f docker-compose.yml -f docker-compose.sandbox.yml stop postgres
}

Write-Host "Sandbox stopped."
