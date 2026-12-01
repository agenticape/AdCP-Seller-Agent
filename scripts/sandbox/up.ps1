# One-command mock sandbox for Windows (PowerShell).
# Starts Compose Postgres, migrates, seeds the mock demo tenant, and serves MCP and A2A.
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

if ($env:SANDBOX_ADAPTER -and $env:SANDBOX_ADAPTER -ne "mock") {
    Write-Error "This sandbox runs the mock adapter only."
    exit 2
}

$Port = if ($env:SANDBOX_PORT) { $env:SANDBOX_PORT } else { "8000" }
$PgPort = if ($env:SANDBOX_POSTGRES_PORT) { $env:SANDBOX_POSTGRES_PORT } else { "5432" }

function Require-Command([string]$Name, [string]$Hint) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Write-Error "Missing '$Name'. $Hint"
        exit 1
    }
}

Require-Command "docker" "Install Docker Desktop and start it, then re-run."
Require-Command "uv" "Install uv from https://docs.astral.sh/uv/getting-started/installation/ and re-run."

uv sync
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
uv run python scripts/sandbox/envfile.py --port $Port --postgres-port $PgPort
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

foreach ($name in @(
        "FLY_APP_NAME", "SALES_AGENT_DOMAIN", "ADCP_AGENT_URL",
        "GAM_OAUTH_CLIENT_ID", "GAM_OAUTH_CLIENT_SECRET",
        "GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_APPLICATION_CREDENTIALS_JSON",
        "PRODUCTION"
    )) {
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
}

Get-Content .env | ForEach-Object {
    $line = $_.Trim()
    if (-not $line -or $line.StartsWith("#")) { return }
    if ($line.StartsWith("export ")) { $line = $line.Substring(7).Trim() }
    $eq = $line.IndexOf("=")
    if ($eq -lt 1) { return }
    $key = $line.Substring(0, $eq).Trim()
    $value = $line.Substring($eq + 1).Trim()
    if ($value.Length -ge 2 -and (($value.StartsWith("'") -and $value.EndsWith("'")) -or ($value.StartsWith('"') -and $value.EndsWith('"')))) {
        $value = $value.Substring(1, $value.Length - 2)
    }
    Set-Item -Path "Env:$key" -Value $value
}

$env:SANDBOX_POSTGRES_PORT = $PgPort
$env:PYTHONUNBUFFERED = "1"

docker compose -f docker-compose.yml -f docker-compose.sandbox.yml up -d --wait postgres
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

uv run python scripts/ops/migrate.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
uv run python scripts/sandbox/seed_demo.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

function Test-Health([string]$Url) {
    try {
        Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 | Out-Null
        return $true
    } catch {
        return $false
    }
}

$v4 = Test-Health "http://127.0.0.1:${Port}/health"
$v6 = Test-Health "http://[::1]:${Port}/health"
if ($v4 -and $v6) {
    Write-Host "Server is already listening on 127.0.0.1:${Port} and [::1]:${Port}."
} elseif ($v4 -or $v6) {
    Write-Error "Port ${Port} is in use, but not on both 127.0.0.1 and ::1. Stop the other process and re-run."
    exit 1
} else {
    New-Item -ItemType Directory -Force -Path .sandbox | Out-Null
    $proc = Start-Process -FilePath "uv" `
        -ArgumentList @("run", "python", "scripts/sandbox/serve.py") `
        -WorkingDirectory $Root `
        -RedirectStandardOutput ".sandbox/server.log" `
        -RedirectStandardError ".sandbox/server.err" `
        -PassThru -WindowStyle Hidden
    Set-Content -Path .sandbox/server.pid -Value $proc.Id
    $ready = $false
    foreach ($i in 1..90) {
        if ((Test-Health "http://127.0.0.1:${Port}/health") -and (Test-Health "http://[::1]:${Port}/health")) {
            $ready = $true
            break
        }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) {
        Write-Error "Server did not become reachable on 127.0.0.1 and ::1. See .sandbox/server.log and .sandbox/server.err."
        exit 1
    }
}

uv run python scripts/sandbox/banner.py
