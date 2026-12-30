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
rules = {rule.rule for rule in app.url_map.iter_rules()}
print(f"\nOK  Quart application imported; {len(rules)} HTTP/WebSocket routes registered.")
if "/api/electrical/model" not in rules or "/api/electrical/analyze/dc" not in rules:
    raise SystemExit("E-Workbench API routes were not registered")
print("OK  TruckCAD web routes imported.")
print("OK  E-Workbench electrical API routes imported.")
print("INFO CadQuery is isolated in the dedicated geometry-worker interpreter.")
