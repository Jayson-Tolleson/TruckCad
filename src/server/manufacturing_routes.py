"""Additive Quart routes for the separate CNC and LinuxCNC browser workspaces.

Register manufacturing_bp from the existing GeoParametric3D Quart application.
The blueprint serves only static workspace assets; it does not modify CAD state,
connect to a physical controller, or install a machine-control endpoint.
"""
from pathlib import Path

from quart import Blueprint, abort, send_file, send_from_directory

WORKSPACE_ROOT = Path(__file__).resolve().parents[1] / "client" / "workspaces"
manufacturing_bp = Blueprint("manufacturing_workspaces", __name__, url_prefix="/cad/workspaces")


@manufacturing_bp.get("/cnc")
async def cnc_workspace():
    return await send_from_directory(WORKSPACE_ROOT, "cnc.html")


@manufacturing_bp.get("/linuxcnc")
async def linuxcnc_workspace():
    return await send_from_directory(WORKSPACE_ROOT, "linuxcnc.html")


@manufacturing_bp.get("/assets/<path:filename>")
async def workspace_assets(filename: str):
    candidate = (WORKSPACE_ROOT / "assets" / filename).resolve()
    if WORKSPACE_ROOT.resolve() not in candidate.parents:
        abort(404)
    if not candidate.is_file():
        abort(404)
    return await send_file(candidate)
