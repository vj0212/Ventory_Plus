#!/usr/bin/env bash
# One-shot local setup for an apt-based Linux machine (Ubuntu/Debian, WSL2).
# Installs everything userspace (uv, Python 3.11 venvs, Node 24, Yarn 1, MongoDB)
# and uses apt only for libgomp1/python3-venv/curl when they are missing.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOCAL_PREFIX="${HOME}/.local"
BIN="${LOCAL_PREFIX}/bin"
OPT="${LOCAL_PREFIX}/opt"
mkdir -p "$BIN" "$OPT" "$ROOT/.dev"

log() { printf '\n[ventory] %s\n' "$*"; }

need_apt=()
command -v curl >/dev/null 2>&1 || need_apt+=("curl")
command -v tar >/dev/null 2>&1 || need_apt+=("tar")
command -v make >/dev/null 2>&1 || need_apt+=("make")
command -v python3 >/dev/null 2>&1 || need_apt+=("python3")
if ! ldconfig -p 2>/dev/null | grep libgomp >/dev/null && \
   [[ -z "$(find /usr/lib /lib -name 'libgomp.so*' -print -quit 2>/dev/null)" ]]; then
  need_apt+=("libgomp1")   # LightGBM's Linux wheel links against this
fi
python3 -c 'import ensurepip' >/dev/null 2>&1 || need_apt+=("python3-venv")

if [ ${#need_apt[@]} -gt 0 ]; then
  log "Installing system packages: ${need_apt[*]}"
  if [[ "$(id -u)" == 0 ]]; then
    apt-get update -y
    apt-get install -y "${need_apt[@]}"
  elif command -v sudo >/dev/null 2>&1; then
    sudo apt-get update -y
    sudo apt-get install -y "${need_apt[@]}"
  else
    echo "Missing system packages: ${need_apt[*]}. Install them as root and re-run." >&2
    exit 1
  fi
fi

export PATH="$BIN:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  log "Installing uv"
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$BIN:$PATH"

log "Installing Python 3.11 and backend dependencies"
uv python install 3.11
uv venv --python 3.11 --allow-existing "$ROOT/backend/.venv"
uv pip install --python "$ROOT/backend/.venv/bin/python" \
  -r "$ROOT/backend/requirements.txt"

if [[ "${1:-}" == "--dev" ]]; then
  uv pip install --python "$ROOT/backend/.venv/bin/python" -r "$ROOT/backend/requirements-dev.txt"
  uv venv --allow-existing --python 3.11 "$ROOT/pipeline/.venv"
  uv pip install --python "$ROOT/pipeline/.venv/bin/python" -r "$ROOT/pipeline/requirements.txt"
fi

NODE_VERSION="${NODE_VERSION:-}"
if ! command -v node >/dev/null 2>&1 || [ "$(node -v | sed 's/^v//;s/\..*//')" -lt 24 ]; then
  log "Installing Node.js 24"
  case "$(uname -m)" in
    x86_64) node_arch=x64 ;;
    aarch64|arm64) node_arch=arm64 ;;
    *) echo "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
  esac
  tmp="$(mktemp -d)"
  node_release="${NODE_VERSION:+v$NODE_VERSION}"
  node_url="https://nodejs.org/dist/${node_release:-latest-v24.x}"
  curl -fsSL --retry 3 "$node_url/SHASUMS256.txt" -o "$tmp/sums"
  node_archive="$(awk -v suffix="-linux-${node_arch}.tar.gz" 'substr($2,length($2)-length(suffix)+1)==suffix {print $2; exit}' "$tmp/sums")"
  [[ "$node_archive" == node-v*-linux-"$node_arch".tar.gz ]] || { echo "No matching Node archive in $node_url" >&2; exit 1; }
  curl -fsSL --retry 3 "$node_url/$node_archive" -o "$tmp/$node_archive"
  (cd "$tmp" && awk -v name="$node_archive" '$2==name' sums | sha256sum -c -)
  tar -xzf "$tmp/$node_archive" -C "$tmp"
  rm -rf "$OPT/node"
  mv "$tmp/${node_archive%.tar.gz}" "$OPT/node"
  ln -sf "$OPT/node/bin/node" "$BIN/node"
  ln -sf "$OPT/node/bin/npm" "$BIN/npm"
  ln -sf "$OPT/node/bin/npx" "$BIN/npx"
  rm -rf "$tmp"
fi
export PATH="$BIN:$PATH"

if ! command -v yarn >/dev/null 2>&1; then
  log "Installing Yarn 1"
  npm install --global --prefix "$LOCAL_PREFIX" yarn@1.22.22
fi

log "Installing frontend dependencies"
(cd "$ROOT/frontend" && yarn install --frozen-lockfile && yarn build)

if ! command -v mongod >/dev/null 2>&1; then
  log "Installing MongoDB Community"
  mongo_version="${MONGODB_VERSION:-8.0.16}"
  case "$(uname -m)" in
    x86_64) mongo_arch=x86_64 ;;
    aarch64|arm64) mongo_arch=aarch64 ;;
    *) echo "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
  esac
  os_tag="ubuntu2404"
  . /etc/os-release 2>/dev/null || true
  if [ "${VERSION_ID:-}" = "22.04" ]; then os_tag="ubuntu2204"; fi
  tmp="$(mktemp -d)"
  url="https://fastdl.mongodb.org/linux/mongodb-linux-${mongo_arch}-${os_tag}-${mongo_version}.tgz"
  curl -fsSL "$url" -o "$tmp/mongo.tgz"
  tar -xzf "$tmp/mongo.tgz" -C "$tmp"
  rm -rf "$OPT/mongodb"
  mv "$tmp/mongodb-linux-${mongo_arch}-${os_tag}-${mongo_version}" "$OPT/mongodb"
  ln -sf "$OPT/mongodb/bin/mongod" "$BIN/mongod"
  [ -x "$OPT/mongodb/bin/mongosh" ] && ln -sf "$OPT/mongodb/bin/mongosh" "$BIN/mongosh" || true
  rm -rf "$tmp"
fi

if [ ! -f "$ROOT/backend/.env" ]; then
  cp "$ROOT/backend/.env.example" "$ROOT/backend/.env"
  log "Created backend/.env from .env.example"
fi

mkdir -p "$ROOT/.dev/mongo"
MONGOD_PATH="$(command -v mongod || true)"
[ -x "$BIN/mongod" ] && MONGOD_PATH="$BIN/mongod"
{
  printf 'export MONGOD_BIN=%q\n' "$MONGOD_PATH"
  printf 'export MONGODB_DATA=%q\n' "$ROOT/.dev/mongo"
} > "$ROOT/scripts/local.env"

log "Setup complete. Run: bash scripts/dev.sh"
