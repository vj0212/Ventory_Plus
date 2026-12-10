#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
python_bin="${PYTHON:-python3}"
"$python_bin" -m venv .dev/benchmark
.dev/benchmark/bin/python -m pip --disable-pip-version-check install -q -r pipeline/requirements-benchmark.txt >&2
exec .dev/benchmark/bin/python pipeline/scripts/benchmark.py
