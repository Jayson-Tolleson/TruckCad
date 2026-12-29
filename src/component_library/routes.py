from __future__ import annotations

from quart import Blueprint, jsonify, request
from .digikey_adapter import get_digikey_adapter_status, search_digikey
from .grainger_adapter import get_grainger_adapter_status, search_grainger
from .mcmaster_adapter import get_mcmaster_adapter_status, search_mcmaster
from .mouser_adapter import get_mouser_adapter_status, search_mouser
from .repository import CATEGORIES, SUPPLIERS, get_repository

bp = Blueprint("component_library", __name__, url_prefix="/api/component-library")


def _error(message: str, status: int = 400):
    return jsonify({"status": "error", "error": message}), status


@bp.get("/status")
async def status():
    repo = get_repository()
    dk = get_digikey_adapter_status()
    ms = get_mouser_adapter_status()
    mc = get_mcmaster_adapter_status()
    gr = get_grainger_adapter_status()
    live_enabled = bool(
        dk["provider_status"].get("digikey_enabled")
        or ms["provider_status"].get("mouser_enabled")
        or mc["provider_status"].get("mcmaster_enabled")
        or gr["provider_status"].get("grainger_enabled")
    )
    return jsonify({
        "status": "success",
        "categories": CATEGORIES,
        "suppliers": repo.provider_status(),
        "adapters": {"digikey": dk, "mouser": ms, "mcmaster": mc, "grainger": gr},
        "digikey_adapter": dk,
        "mouser_adapter": ms,
        "mcmaster_adapter": mc,
        "grainger_adapter": gr,
        "capabilities": {
            "local_search": True, "asset_provenance": True, "local_acquisition": True,
            "live_supplier_search": live_enabled, "remote_asset_download": False,
            "cad_preview": "asset-reference",
        },
    })


@bp.get("/search")
async def search():
    args = request.args
    query = args.get("q", "")
    category = args.get("category", "All components")
    supplier = args.get("supplier", "All suppliers")
    limit = int(args.get("limit", 60))
    results = list(get_repository().search(query, category, supplier, limit))
    warnings = []
    seen = {
        (str(r.get("supplier") or "").lower(), str(r.get("manufacturer_part_number") or r.get("name") or "").lower())
        for r in results
    }

    def _merge(rows, part_key):
        for row in rows:
            key = (str(row.get("supplier") or "").lower(), str(row.get("manufacturer_part_number") or row.get("name") or "").lower())
            if key not in seen:
                seen.add(key)
                results.append(row)

    q_clean = query.strip()
    if q_clean:
        for sup_name, fn, part_key in (
            ("DigiKey", search_digikey, "digikey_part_number"),
            ("Mouser", search_mouser, "mouser_part_number"),
            ("McMaster-Carr", search_mcmaster, "mcmaster_part_number"),
            ("Grainger", search_grainger, "grainger_item_number"),
        ):
            if supplier in ("All suppliers", sup_name):
                rows, err = fn(q_clean, limit=min(limit, 25))
                _merge(rows, part_key)
                if err:
                    warnings.append({"supplier": sup_name, "error": err})

    return jsonify({
        "status": "success", "query": query, "category": category, "supplier": supplier,
        "results": results, "count": len(results), "supplier_warnings": warnings,
        "message": "Local library + supplier adapter fallback." if warnings else "Local library + enabled supplier adapter results.",
    })


@bp.get("/components/<component_id>")
async def component_detail(component_id):
    record = get_repository().get_component(component_id)
    return jsonify({"status": "success", "component": record}) if record else _error("Component not found", 404)


@bp.post("/acquire")
async def acquire():
    data = await request.get_json(silent=True) or {}
    record = get_repository().create_component(data)
    return jsonify({"status": "success", "component": record, "acquisition": "local_record_created"}), 201


@bp.post("/components/<component_id>/assets")
async def add_asset(component_id):
    data = await request.get_json(silent=True) or {}
    asset = get_repository().add_asset(component_id, data)
    return jsonify({"status": "success", "asset": asset}), 201


def register_component_library_routes(app):
    app.register_blueprint(bp)
