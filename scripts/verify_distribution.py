from __future__ import annotations
import json
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
required = [
    "src/server/app.py",
    "src/client/index.html",
    "src/client/js/truckcad_ui.js",
    "src/truckcad/manager.py",
    "src/truckcad/routes.py",
    "src/truckcad/cad_worker.py",
    "src/truckcad/reference_drivetrain/assemblies/build_full_drivetrain.py",
    "scripts/check_runtime.py",
    "scripts/check_runtime.sh",
    "scripts/check_cad_worker.sh",
    "requirements-cadquery-worker.txt",
    "projects/TruckCAD_GM_4x4_Starter.truckcad",
]
missing = [name for name in required if not (root / name).is_file()]
if missing:
    print("Missing distribution files:", *missing, sep="\n  ", file=sys.stderr)
    raise SystemExit(2)

project = root / "projects/TruckCAD_GM_4x4_Starter.truckcad"
if not zipfile.is_zipfile(project):
    raise SystemExit("Starter .truckcad file is not a valid ZIP archive")
with zipfile.ZipFile(project) as zf:
    names = set(zf.namelist())
    if "manifest.json" not in names:
        raise SystemExit("Starter .truckcad archive has no root manifest.json")
    manifest = json.loads(zf.read("manifest.json"))
    categories = manifest.get("categories", {})
    if len(categories) != 7:
        raise SystemExit(f"Expected 7 vehicle categories, found {len(categories)}")

app = (root / "src/server/app.py").read_text(encoding="utf-8")
html = (root / "src/client/index.html").read_text(encoding="utf-8")
routes = (root / "src/truckcad/routes.py").read_text(encoding="utf-8")
if "register_truckcad_routes(app)" not in app:
    raise SystemExit("GeoParametric3D server does not register TruckCAD routes")
if "truckcad_ui.js" not in html:
    raise SystemExit("GeoParametric3D GUI does not load the TruckCAD workspace")
if "def _run_cadquery_worker" not in routes:
    raise SystemExit("TruckCAD routes do not use the isolated CadQuery worker")
print("Distribution structure: PASS")
print("Starter project archive: PASS")
print("TruckCAD GUI/server integration: PASS")
print("Isolated CadQuery worker bridge: PASS")
