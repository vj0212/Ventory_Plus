#!/usr/bin/env bash
# Start MongoDB (if needed), FastAPI on :8001 and serve the built UI on the same port.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
[ -f "$ROOT/scripts/local.env" ] && . "$ROOT/scripts/local.env"
export PATH="${HOME}/.local/bin:$PATH"
mkdir -p "$ROOT/.dev/mongo"

export VENTORY_FAST_BOOT="${VENTORY_FAST_BOOT:-1}"
export VENTORY_BOOT_CONCURRENCY="${VENTORY_BOOT_CONCURRENCY:-1}"
export APP_PUBLIC_URL="${APP_PUBLIC_URL:-http://127.0.0.1:8001}"

if [[ ! -x "$ROOT/backend/.venv/bin/uvicorn" || ! -f "$ROOT/frontend/dist/index.html" ]]; then
  echo "Run bash scripts/setup.sh first." >&2
  exit 1
fi

mongo_pid=""
cleanup() {
  if [[ -n "$mongo_pid" ]]; then
    kill "$mongo_pid" 2>/dev/null || true
    wait "$mongo_pid" 2>/dev/null || true
  fi
}
trap cleanup EXIT
if ! "$ROOT/backend/.venv/bin/python" -c 'from pymongo import MongoClient; MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=1000).admin.command("ping")' 2>/dev/null; then
  setsid "${MONGOD_BIN:-mongod}" --dbpath "${MONGODB_DATA:-$ROOT/.dev/mongo}" --bind_ip 127.0.0.1 \
    --port 27017 --nounixsocket --logpath "$ROOT/.dev/mongo/mongod.log" --logappend &
  mongo_pid=$!
  "$ROOT/backend/.venv/bin/python" -c 'from pymongo import MongoClient; MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=15000).admin.command("ping")'
fi
echo "[ventory] Command center http://127.0.0.1:8001/ | Ctrl-C stops this session"
cd "$ROOT/backend"
.venv/bin/uvicorn server:app --host 127.0.0.1 --port 8001
