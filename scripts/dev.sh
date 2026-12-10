#!/usr/bin/env bash
# Start MongoDB (if needed), FastAPI on :8001 and Vite on :3000.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
[ -f "$ROOT/scripts/local.env" ] && . "$ROOT/scripts/local.env"
export PATH="${HOME}/.local/bin:$PATH"
mkdir -p "$ROOT/.dev/mongo"

# Small WSL VM / laptop: train the three stores sequentially to avoid a 3x memory spike.
# Full LightGBM + Prophet still run; set VENTORY_FAST_BOOT=1 for the lowest-memory mode.
if [ -z "${VENTORY_BOOT_CONCURRENCY:-}" ]; then
  avail_kb="$(awk '/MemAvailable/ {print $2}' /proc/meminfo 2>/dev/null || echo 999999)"
  avail_mb=$(( ${avail_kb:-999999} / 1024 ))
  if [ "$avail_mb" -lt 4500 ]; then
    export VENTORY_BOOT_CONCURRENCY=1
    echo "[ventory] ${avail_mb} MiB available: sequential store training (full models)"
  fi
fi

if [ ! -x "$ROOT/backend/.venv/bin/uvicorn" ] || [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "Dependencies are missing. Run: make setup" >&2
  exit 1
fi

if ! pgrep -x mongod >/dev/null 2>&1; then
  echo "[ventory] starting mongod"
  "${MONGOD_BIN:-mongod}" --dbpath "${MONGODB_DATA:-$ROOT/.dev/mongo}" \
    --bind_ip 127.0.0.1 --port 27017 --fork --logpath "$ROOT/.dev/mongo/mongod.log"
fi

( cd "$ROOT/backend" && exec .venv/bin/uvicorn server:app --host 127.0.0.1 --port 8001 --reload ) \
  >"$ROOT/.dev/backend.log" 2>&1 &
BACK=$!
( cd "$ROOT/frontend" && exec yarn dev ) >"$ROOT/.dev/frontend.log" 2>&1 &
FRONT=$!

cleanup() { kill "$BACK" "$FRONT" 2>/dev/null || true; }
trap cleanup INT TERM EXIT

echo "Backend  http://127.0.0.1:8001  (logs: .dev/backend.log)"
echo "Frontend http://localhost:3000  (logs: .dev/frontend.log)"
echo "Press Ctrl-C to stop."
wait
