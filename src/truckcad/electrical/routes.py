from __future__ import annotations
import json
import os
from pathlib import Path
from quart import Blueprint, jsonify, request
from .core import ElectricalWorkbench, ElectricalError, COMPONENT_CATALOG, BATTERY_CHEMISTRIES, WIRE_TYPES, ELECTRICAL_DOMAINS
from ..routes import manager as _project_manager

bp = Blueprint("electrical_workbench", __name__, url_prefix="/api/electrical")
workbench = ElectricalWorkbench()
_STATE_PATH = Path(__file__).resolve().parents[3] / "instance" / "electrical_workbench.json"
_loaded_project_id = "__UNLOADED__"


def _active_state_path():
    project_id = _project_manager.active_project_id()
    if project_id:
        return _project_manager.project_file_path("electrical/electrical_model.json", project_id), project_id
    return _STATE_PATH, None


def _load_for_active_project():
    global _loaded_project_id, workbench
    path, project_id = _active_state_path()
    if project_id == _loaded_project_id:
        return
    candidate = ElectricalWorkbench()
    try:
        if path.is_file():
            candidate.load_snapshot(json.loads(path.read_text(encoding="utf-8")))
    except Exception:
        # A malformed prior session must not prevent the CAD workstation from starting.
        candidate = ElectricalWorkbench()
    workbench = candidate
    _loaded_project_id = project_id


def _persist():
    path, project_id = _active_state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(workbench.snapshot(), indent=2, allow_nan=False), encoding="utf-8")
    os.replace(temporary, path)
    global _loaded_project_id
    _loaded_project_id = project_id


@bp.before_request
async def _load_project_electrical_state():
    _load_for_active_project()


def _error(exc, status=400):
    return jsonify({"status": "error", "error": str(exc)}), status

@bp.get("/catalog")
async def catalog():
    return jsonify({"components": COMPONENT_CATALOG, "battery_chemistries": BATTERY_CHEMISTRIES, "wire_types": WIRE_TYPES, "domains": ELECTRICAL_DOMAINS})

@bp.get("/model")
async def get_model():
    return jsonify(workbench.snapshot())

@bp.post("/reset")
async def reset_model():
    model = workbench.reset()
    _persist()
    return jsonify({"status": "success", "model": model})

@bp.post("/domain")
async def set_domain():
    data = await request.get_json() or {}
    try:
        domain = workbench.set_domain(data.get("domain"))
        _persist()
        return jsonify({"status": "success", "domain": domain})
    except (ElectricalError, TypeError, ValueError) as exc:
        return _error(exc)

@bp.post("/nodes")
async def add_node():
    data = await request.get_json() or {}
    try:
        node_id = workbench.add_node(data.get("name", "Node"), data.get("ground", False), data.get("id"))
        _persist()
        return jsonify({"status": "success", "node_id": node_id, "model": workbench.snapshot()})
    except (ElectricalError, TypeError, ValueError) as exc:
        return _error(exc)

@bp.post("/components")
async def add_component():
    data = await request.get_json() or {}
    try:
        kind = data.pop("kind")
        component = workbench.add_component(kind, **data)
        _persist()
        return jsonify({"status": "success", "component": component, "model": workbench.snapshot()})
    except (ElectricalError, TypeError, ValueError, KeyError) as exc:
        return _error(exc)

@bp.post("/wires")
async def add_wire():
    data = await request.get_json() or {}
    try:
        wire = workbench.add_wire(**data)
        _persist()
        return jsonify({"status": "success", "wire": wire, "model": workbench.snapshot()})
    except (ElectricalError, TypeError, ValueError) as exc:
        return _error(exc)

@bp.post("/battery-packs")
async def add_battery_pack():
    data = await request.get_json() or {}
    try:
        pack = workbench.create_prismatic_pack(**data)
        _persist()
        return jsonify({"status": "success", "battery_pack": pack, "model": workbench.snapshot()})
    except (ElectricalError, TypeError, ValueError) as exc:
        return _error(exc)

@bp.post("/battery-packs/<pack_id>/bms")
async def update_bms(pack_id):
    data = await request.get_json() or {}
    try:
        bms = workbench.set_bms_state(pack_id, **data)
        _persist()
        return jsonify({"status": "success", "bms": bms})
    except (ElectricalError, TypeError, ValueError) as exc:
        return _error(exc)

@bp.post("/analyze/dc")
async def analyze_dc():
    try:
        analysis = workbench.analyze_dc()
        _persist()
        return jsonify({"status": "success", "analysis": analysis})
    except (ElectricalError, ValueError) as exc:
        return _error(exc)

@bp.post("/measure")
async def measure():
    data = await request.get_json() or {}
    try:
        reading = workbench.measure(**data)
        _persist()
        return jsonify({"status": "success", "reading": reading})
    except (ElectricalError, TypeError, ValueError) as exc:
        return _error(exc)


def register_electrical_routes(app):
    app.register_blueprint(bp)
