#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
"${PYTHON:-python3}" -m venv .dev/replay
.dev/replay/bin/python -m pip install -q -r pipeline/requirements-replay.txt
export VENTORY_FAST_BOOT="${VENTORY_FAST_BOOT:-1}"
exec .dev/replay/bin/python pipeline/scripts/run_local_dbt.py --dbt .dev/replay/bin/dbt --hours "${1:-24}"
