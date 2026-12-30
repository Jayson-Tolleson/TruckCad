#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB_PYTHON="${GP3D_WEB_PYTHON:-$HOME/Jay/bin/python}"
PORT="${GP3D_PREVIEW_PORT:-5001}"
[[ -x "$WEB_PYTHON" ]] || { echo "Web runtime not executable: $WEB_PYTHON" >&2; exit 2; }
[[ "$PORT" =~ ^[0-9]+$ ]] || { echo "Invalid preview port: $PORT" >&2; exit 2; }
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
printf 'Starting vNext preview on 127.0.0.1:%s (loopback only).\n' "$PORT"
printf 'Use an SSH tunnel from your workstation to reach it.\n'
exec "$WEB_PYTHON" - "$PORT" <<'PY'
import sys
from src.server.app import run_workstation
run_workstation(host="127.0.0.1", port=int(sys.argv[1]))
PY
