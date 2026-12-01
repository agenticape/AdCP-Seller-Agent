#!/usr/bin/env bash
# One-command mock sandbox for macOS and Linux.
# Starts Compose Postgres, migrates, seeds the mock demo tenant, and serves MCP and A2A.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

if [[ "${SANDBOX_ADAPTER:-mock}" != "mock" ]]; then
  echo "This sandbox runs the mock adapter only." >&2
  exit 2
fi

PORT="${SANDBOX_PORT:-8000}"
PGPORT="${SANDBOX_POSTGRES_PORT:-5432}"

need() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing '$1'. $2" >&2
    exit 1
  fi
}

need docker "Install Docker Desktop and start it, then re-run."
need uv "Install uv from https://docs.astral.sh/uv/getting-started/installation/ and re-run."
need curl "Install curl and re-run."

if ! docker info >/dev/null 2>&1; then
  echo "Docker is installed but the daemon is not running." >&2
  exit 1
fi

uv sync
uv run python scripts/sandbox/envfile.py --port "$PORT" --postgres-port "$PGPORT"

# Parent-shell values that would aim this process at a real deployment.
unset FLY_APP_NAME SALES_AGENT_DOMAIN ADCP_AGENT_URL \
  GAM_OAUTH_CLIENT_ID GAM_OAUTH_CLIENT_SECRET \
  GOOGLE_APPLICATION_CREDENTIALS GOOGLE_APPLICATION_CREDENTIALS_JSON \
  PRODUCTION || true

set -a
# shellcheck disable=SC1091
source .env
set +a

export SANDBOX_POSTGRES_PORT="$PGPORT"
export PYTHONUNBUFFERED=1

docker compose -f docker-compose.yml -f docker-compose.sandbox.yml up -d --wait postgres

uv run python scripts/ops/migrate.py
uv run python scripts/sandbox/seed_demo.py

health_v4() { curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; }
health_v6() { curl -g -sf "http://[::1]:${PORT}/health" >/dev/null 2>&1; }

if health_v4 && health_v6; then
  echo "Server is already listening on 127.0.0.1:${PORT} and [::1]:${PORT}."
elif health_v4 || health_v6; then
  echo "Port ${PORT} is in use, but not on both 127.0.0.1 and ::1." >&2
  echo "Stop the other process (./scripts/sandbox/down.sh) and re-run." >&2
  exit 1
else
  mkdir -p .sandbox
  # Monitor mode gives the server its own process group on Linux and macOS
  # (setsid is not on macOS). nohup keeps it alive after this script exits.
  set -m
  nohup uv run python scripts/sandbox/serve.py >.sandbox/server.log 2>&1 &
  echo $! >.sandbox/server.pid
  set +m
  ready=0
  for _ in $(seq 1 90); do
    if health_v4 && health_v6; then
      ready=1
      break
    fi
    sleep 1
  done
  if [[ "$ready" != 1 ]]; then
    echo "Server did not become reachable on 127.0.0.1 and ::1. Log:" >&2
    tail -n 80 .sandbox/server.log >&2 || true
    exit 1
  fi
fi

uv run python scripts/sandbox/banner.py
