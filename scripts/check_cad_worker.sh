#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${GP3D_CADQUERY_PYTHON:-$ROOT/.venv/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  echo "CadQuery worker interpreter not executable: $PYTHON" >&2
  echo "Create $ROOT/.venv and install cadquery there, or set GP3D_CADQUERY_PYTHON." >&2
  exit 2
fi
"$PYTHON" - <<'PY'
import cadquery as cq
import OCP
shape = cq.Workplane("XY").box(10, 20, 30).val()
assert shape.isValid()
assert len(shape.Solids()) == 1
print("CadQuery:", cq.__version__)
print("OCP:", getattr(OCP, "__version__", "available"))
print("B-rep construction/validation: PASS")
PY
