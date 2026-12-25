#!/usr/bin/env python3
"""Check the GeoParametric3D web runtime (CadQuery runs in a separate worker)."""
from __future__ import annotations
import importlib
import sys

required = ["quart", "hypercorn", "numpy", "trimesh", "OCP"]
missing = []
for name in required:
    try:
        module = importlib.import_module(name)
        version = getattr(module, "__version__", "")
        print(f"OK  {name}" + (f" ({version})" if version else ""))
    except Exception as exc:
        missing.append((name, repr(exc)))
        print(f"MISSING/ERROR  {name}: {exc}")

if missing:
    print("\nWeb runtime dependencies are incomplete. No live server was started.", file=sys.stderr)
    raise SystemExit(2)

from src.server.app import app  # noqa: E402
print(f"\nOK  Quart application imported; {len(list(app.url_map.iter_rules()))} HTTP/WebSocket routes registered.")
print("OK  TruckCAD web routes imported.")
print("INFO CadQuery is isolated in the dedicated geometry-worker interpreter.")
