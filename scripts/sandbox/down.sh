#!/usr/bin/env bash
# Stop the sandbox server and the Compose Postgres service. The database volume is kept.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

if [[ -f .sandbox/server.pid ]]; then
  pid="$(cat .sandbox/server.pid)"
  if [[ -n "$pid" ]]; then
    kill -- "-${pid}" 2>/dev/null || kill "$pid" 2>/dev/null || true
  fi
  rm -f .sandbox/server.pid
fi

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  docker compose -f docker-compose.yml -f docker-compose.sandbox.yml stop postgres
fi

echo "Sandbox stopped."
