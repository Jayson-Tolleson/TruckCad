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
    "src/truckcad/electrical/core.py",
    "src/truckcad/electrical/routes.py",
    "src/truckcad/electrical/battery_geometry.py",
    "src/client/js/electrical_workbench.js",
    "src/client/js/breadboard_lab.js",
    "src/client/js/pcb_workbench.js",
    "src/client/js/contextual_pane_host.js",
    "src/client/js/action_pane_ui.js",
    "src/core/feature_ops.py",
    "src/core/sketch_ops.py",
    "src/core/document.py",
    "src/client/js/input_controller.js",
    "tests/test_gui_feature_geometry.py",
    "tests/test_document_duplicate.py",
    "scripts/test_selection_manager_marquee.mjs",
    "scripts/test_clipboard_copy_paste.mjs",
    "docs/PHASE10_COPY_PASTE_SELECTION_MANAGER.md",
    "scripts/test_frontend_workbenches.mjs",
    "scripts/test_contextual_pane_host.mjs",
    "scripts/test_feature_command_workflow.mjs",
    "scripts/test_sketch_plane_workflow.mjs",
    "scripts/test_sketch_dag_pocket.mjs",
    "docs/GUI_UNIFICATION_PHASE_5_SKETCH_AND_FEATURE_REPAIRS.md",
    "docs/GUI_UNIFICATION_PHASE_6_EXTRUDE_COMMIT_LIFECYCLE.md",
    "docs/GUI_UNIFICATION_PHASE_7_LIVE_SKETCH_DAG_LIFECYCLE.md",
    "scripts/test_sketch_live_dag_lifecycle.mjs",
    "scripts/test_sketch_commit_action_pane.mjs",
    "docs/GUI_UNIFICATION_PHASE_9_SKETCH_TWO_STAGE_COMMIT.md",
    "data/electrical/catalog.json",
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
if "register_electrical_routes(app)" not in app:
    raise SystemExit("GeoParametric3D server does not register E-Workbench routes")
if "truckcad_ui.js" not in html:
    raise SystemExit("GeoParametric3D GUI does not load the TruckCAD workspace")
if "electrical_workbench.js" not in html:
    raise SystemExit("GeoParametric3D GUI does not load the E-Workbench")
workbench = (root / "src/client/js/electrical_workbench.js").read_text(encoding="utf-8")
if "BreadboardLab" not in workbench or "PCBWorkbench" not in workbench:
    raise SystemExit("E-Workbench does not integrate the breadboard and PCB modules")
# The assembly/joint toolbar is mounted as a dedicated top-level ribbon bar
# in index.html, not by a ToolbarUI._mountAssemblyBar() method.
if 'id="gp3d-assembly-bar"' not in html or "#gp3d-assembly-bar" not in html:
    raise SystemExit("Assembly/joint toolbar is not present in the top ribbon markup/styles")
if "def _run_cadquery_worker" not in routes:
    raise SystemExit("TruckCAD routes do not use the isolated CadQuery worker")
print("Distribution structure: PASS")
print("Starter project archive: PASS")
print("TruckCAD GUI/server integration: PASS")
print("Isolated CadQuery worker bridge: PASS")
print("General electrical subsystem: PASS")
print("Breadboard and PCB workbench integration: PASS")
print("Assembly top-ribbon integration: PASS")

feature_ops = (root / "src/core/feature_ops.py").read_text(encoding="utf-8")
for operation in ("apply_fillet", "apply_chamfer", "apply_hole", "apply_shell", "apply_draft_angle"):
    if f"def {operation}(" not in feature_ops:
        raise SystemExit(f"Missing B-Rep feature executor: {operation}")
if '"FEATURE_FILLET", "FEATURE_CHAMFER", "FEATURE_HOLE", "FEATURE_SHELL"' not in app:
    raise SystemExit("Four contextual feature commands are not dispatched together")
if "datum_plane_definition(" not in app or '"sketch_plane": plane_basis' not in app:
    raise SystemExit("Datum plane orientation/basis metadata is missing")
if "Matrix4.invert(inv, pv)" not in html or "const a00=m[0]" in html:
    raise SystemExit("Sketch plane projection matrix inversion is not wired to the active projection-view matrix")
if "_buildFeatureGuide(tool)" not in (root / "src/client/js/action_pane_ui.js").read_text(encoding="utf-8"):
    raise SystemExit("Visual Tool Operations feature guides are missing")
print("Fillet / Chamfer / Hole / Shell B-Rep executors: PASS")
print("Datum-plane and sketch-plane workflow: PASS")
print("Visual Tool Operations guides: PASS")
sketch_ops = (root / "src/core/sketch_ops.py").read_text(encoding="utf-8")
if 'register_draft_objects(' not in sketch_ops or 'def commit_sketch_to_document(' not in sketch_ops:
    raise SystemExit("Draft Object DAG registration/commit path is missing")
if 'def extrude_committed_sketch(' not in sketch_ops or 'selected_draft_object_ids' not in sketch_ops:
    raise SystemExit("Selected Draft Object Extrude executor is missing")
if 'extrude_committed_sketch(part, raw_dist, selected_draft_ids)' not in app or 'source_draft_object_ids' not in app:
    raise SystemExit("Server-side selected Draft Object Extrude route is missing")
if "const selectedDraftsForExtrude = cmd === 'FEATURE_EXTRUDE'" not in html or 'merged.draft_object_ids = selectedDraftsForExtrude.map((node) => node.id)' not in html:
    raise SystemExit("GUI Draft Object selection is not wired into Extrude")
if 'def loft_sketch_profiles(' not in sketch_ops or 'def sweep_sketch_profile(' not in sketch_ops:
    raise SystemExit("Loft/Sweep sketch B-Rep executors are missing")
if 'def _apply_shell_offset_fallback(' not in feature_ops:
    raise SystemExit("OCP Shell fallback for missing TopTools_ListOfShape is missing")
if 'FEATURE_DRAFT_ANGLE' not in app or 'part_id=feature_target.part_id' not in app:
    raise SystemExit("Legacy Draft Angle alias / selectable Loft-Sweep result ID is missing")
if 'A mouse click without movement is intentionally left as the first' not in html:
    raise SystemExit("Sketch two-click input fix is missing")
if 'command == "FEATURE_POCKET"' not in app or 'pocket_sketch_profiles(' not in app:
    raise SystemExit("Sketch-driven Pocket executor is missing")
if 'window.__gp3dPreviewPocket' not in html:
    raise SystemExit("Sketch-driven Pocket ghost preview is missing")
print("Draft Object DAG commit path: PASS")
print("Individual Draft Object Extrude routing and B-Rep executor: PASS")
print("Loft / Sweep / Draft Angle B-Rep executors: PASS")
print("TopTools_ListOfShape Shell fallback: PASS")
print("Sketch-driven Pocket executor and ghost preview: PASS")

pane_ui = (root / "src/client/js/action_pane_ui.js").read_text(encoding="utf-8")
if "await Promise.resolve(this.onExecute(payload))" not in pane_ui:
    raise SystemExit("Action Pane Commit Operation does not await command completion")
if "commitBtn.textContent = 'Committing…'" not in pane_ui:
    raise SystemExit("Action Pane Commit Operation has no in-flight state")
if "setCommitButtonEnabled(enabled)" not in pane_ui:
    raise SystemExit("Action Pane cannot gate Commit Operation")
if "actionPane.setCommitButtonEnabled?.(true)" not in html:
    raise SystemExit("New Sketch first Commit Operation is not enabled to create the ghost plane")
if "__gp3dActivateSketchPlane(planeConfig)" not in html:
    raise SystemExit("First Commit Operation is not connected to ghost-plane activation")
if "status: 'continue', buttonLabel: 'Commit Operation'" not in html:
    raise SystemExit("Ghost-plane activation does not preserve the second Commit Operation stage")
if "return await window.__gp3dCommitSketchSession()" not in html:
    raise SystemExit("Second Commit Operation is not connected to final sketch hardening")
if "planeSelect.addEventListener('change', activateChosenPlane)" in html:
    raise SystemExit("Plane dropdown incorrectly bypasses the first Commit Operation")
if "setCommitButtonLabel?.('Commit Sketch')" in html:
    raise SystemExit("Sketch workflow changed the original Commit Operation button label")
if "if (cmd === 'FEATURE_EXTRUDE' && data === null)" not in html:
    raise SystemExit("Extrude Action Pane activation route is missing")
if "cmd === 'FEATURE_EXTRUDE' && data && data.document" not in html:
    raise SystemExit("Extrude success response is not wired to document/DAG refresh")
print("Extrude Action Pane commit lifecycle: PASS")

# Sketch entities are upserted into the authoritative DAG while the user draws;
# Commit hardens those same IDs and hides the support plane; Cancel removes the
# provisional session and keeps the sketch active if server-side cleanup fails.
sketch_app_checks = (
    'elif command == "SKETCH_DRAFT_SYNC":',
    'elif command == "SKETCH_DRAFT_CANCEL":',
    'sync_sketch_session_to_document(',
    'finalize_sketch_session(',
    'cancel_sketch_session(',
    'node.parameters["provisional"] = False',
    'support.visible = False',
)
for marker in sketch_app_checks:
    if marker not in app and marker not in sketch_ops:
        raise SystemExit(f"Live sketch lifecycle is missing server operation: {marker}")
if "_queueSketchDraftDagSync()" not in html or "command: 'SKETCH_DRAFT_SYNC'" not in html:
    raise SystemExit("Drawing gestures are not synchronized to the live Draft Object DAG")
if "command: 'SKETCH_DRAFT_CANCEL'" not in html or "Sketch remains active; retry Cancel." not in html:
    raise SystemExit("Sketch Cancel does not reliably remove provisional objects / preserve retry state")
if "type: provisional ? 'DRAFT_PREVIEW'" not in (root / "src/client/js/assembly_tree.js").read_text(encoding="utf-8"):
    raise SystemExit("Provisional Draft Objects are not represented in the Feature History DAG")
print("Live provisional Sketch → Draft Object DAG → Commit / Cancel lifecycle: PASS")

# Phase 10 interaction additions: keep the existing Shift+drag gesture and
# route its geometry query through the currently active Selection Manager filter.
input_controller = (root / "src/client/js/input_controller.js").read_text(encoding="utf-8")
if "getMarqueeSelection(rect, isCrossing, width, height)" not in input_controller:
    raise SystemExit("Selection Manager marquee query is missing")
if "setSelectedEntities(entities)" not in input_controller:
    raise SystemExit("Marquee results do not enter the normal selection state/callback")
if "this.currentFilter" not in input_controller or "Face mode uses the same coplanar triangle groups" not in input_controller or "mode === 'edge'" not in input_controller or "mode === 'vertex'" not in input_controller:
    raise SystemExit("Marquee query is not aware of Part/Face/Edge/Vertex selection filters")
if "onSegment" not in input_controller or "Math.abs(o1) <= epsilon" not in input_controller:
    raise SystemExit("Crossing selection lacks bounded collinear-segment intersection handling")
shift_box = "if (draftState.active || !e.shiftKey || e.button !== 0) return;"
if shift_box not in html:
    raise SystemExit("Original Shift+left-drag box-select gesture was changed or removed")
if "inputCtrl.getMarqueeSelection(" not in html or "inputCtrl.setSelectedEntities(subEntities)" not in html:
    raise SystemExit("Shift+drag box selection does not delegate to the Selection Manager")
if "activeSelectionFilter !== 'part'" not in html:
    raise SystemExit("Shift+drag does not route non-Part filters to sub-entity selection")
print("Original Shift+drag + Selection Manager Part/Face/Edge/Vertex marquee: PASS")

# Ctrl+C/Ctrl+V uses the existing EDIT_DUPLICATE command and the authoritative
# CADDocument duplication method. The clipboard is local to one open document.
if "def duplicate_part(" not in (root / "src/core/document.py").read_text(encoding="utf-8"):
    raise SystemExit("CADDocument independent feature duplication is missing")
if 'elif command == "EDIT_DUPLICATE":' not in app or "cad_document.duplicate_part(source_id, offset_mm=offset)" not in app:
    raise SystemExit("EDIT_DUPLICATE does not dispatch to independent document duplication")
if 'feature_type="FEATURE_COPY"' not in (root / "src/core/document.py").read_text(encoding="utf-8"):
    raise SystemExit("Duplicated part does not receive a FEATURE_COPY history node")
if "if (key === 'c')" not in html or "if (key === 'v')" not in html or "cadFeatureClipboard.documentUuid !== (currentDocument?.uuid || null)" not in html:
    raise SystemExit("Document-scoped Ctrl+C/Ctrl+V clipboard is missing")
if "event.repeat" not in html:
    raise SystemExit("Ctrl+C/Ctrl+V key-repeat guard is missing")
print("Ctrl+C/Ctrl+V independent document + FEATURE_COPY DAG duplication: PASS")
