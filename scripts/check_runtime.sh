#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${GP3D_WEB_PYTHON:-${GP3D_PYTHON:-$HOME/Jay/bin/python}}"
if [[ ! -x "$PYTHON" ]]; then
  echo "GeoParametric3D web Python is not executable: $PYTHON" >&2
  echo "Set GP3D_WEB_PYTHON to the existing platform interpreter." >&2
  exit 2
fi
cd "$ROOT"
PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}" \
  "$PYTHON" "$ROOT/scripts/check_runtime.py"
