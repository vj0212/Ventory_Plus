#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
python_bin="${PYTHON:-python3.11}"
if [[ -z "${PYTHON:-}" ]] && ! command -v "$python_bin" >/dev/null; then python_bin=python3; fi
if ! command -v "$python_bin" >/dev/null; then
  echo "Install 64-bit Python 3.11 or set PYTHON to its executable." >&2
  exit 1
fi
exec "$python_bin" scripts/local_run.py benchmark "$@"
