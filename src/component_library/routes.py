from __future__ import annotations

import asyncio
from pathlib import Path
from .proxy_step_generator import generate_proxy_step
from quart import Blueprint, jsonify, request
from .digikey_adapter import get_digikey_adapter_status, search_digikey
from .grainger_adapter import get_grainger_adapter_status, search_grainger
from .mcmaster_adapter import (
    McMasterAPIError, download_mcmaster_step, get_mcmaster_adapter_status, search_mcmaster,
)
from .mouser_adapter import get_mouser_adapter_status, search_mouser
from .lcsc_adapter import get_lcsc_adapter_status, search_lcsc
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
    lc = get_lcsc_adapter_status()
    live_enabled = bool(
        dk["provider_status"].get("digikey_enabled")
        or ms["provider_status"].get("mouser_enabled")
        or mc["provider_status"].get("api_ready")
        or gr["provider_status"].get("grainger_enabled")
        or lc["provider_status"].get("api_ready")
    )
    return jsonify({
        "status": "success",
        "categories": CATEGORIES,
        "suppliers": repo.provider_status(),
        "adapters": {"digikey": dk, "mouser": ms, "mcmaster": mc, "grainger": gr, "lcsc": lc},
        "digikey_adapter": dk,
        "mouser_adapter": ms,
        "mcmaster_adapter": mc,
        "grainger_adapter": gr,
        "lcsc_adapter": lc,
        "capabilities": {
            "local_search": True, "asset_provenance": True, "local_acquisition": True,
            "live_supplier_search": live_enabled, "remote_asset_download": bool(mc["provider_status"].get("remote_cad_download")),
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
            ("LCSC", search_lcsc, "lcsc_part_number"),
        ):
            if supplier in ("All suppliers", sup_name):
                if sup_name in {"McMaster-Carr", "LCSC"}:
                    rows, err = await asyncio.to_thread(fn, q_clean, limit=min(limit, 25))
                else:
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



@bp.post("/assets/<asset_id>/import")
async def import_registered_cad_asset(asset_id: str):
    """Import an approved local STEP asset through the authoritative OCCT path."""
    import os
    from pathlib import Path

    asset = get_repository().get_asset(asset_id)
    if not asset:
        return _error("Registered CAD asset not found", 404)
    if str(asset.get("asset_type", "")).lower() not in {"step"}:
        return _error("Only native STEP assets can be imported through this action", 415)

    license_status = str(asset.get("license_status") or "unknown").strip().lower().replace(" ", "_")
    verification_status = str(asset.get("verification_status") or "unverified").strip().lower().replace(" ", "_")
    permitted_licenses = {"licensed", "authorized", "permission_granted", "public_domain", "owned", "internal_use_authorized"}
    verified_states = {"verified", "supplier_verified", "manufacturer_verified", "user_owned_verified"}
    if license_status not in permitted_licenses or verification_status not in verified_states:
        return _error("CAD asset is not explicitly licensed and verified for import", 403)

    raw_path = str(asset.get("local_path") or "").strip()
    if not raw_path:
        return _error("CAD asset has no local file. A supplier-specific downloader is required; URL fetching is not enabled here.", 409)

    project_root = Path(__file__).resolve().parents[2]
    configured_roots = [p.strip() for p in os.getenv("GP3D_CAD_ASSET_ROOTS", "").split(os.pathsep) if p.strip()]
    default_roots = [
        project_root / "instance" / "component_library" / "assets",
        project_root / "library",
        project_root / "deliverables",
    ]
    roots = [Path(p).expanduser().resolve() for p in configured_roots] if configured_roots else [p.resolve() for p in default_roots]
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        return _error("CAD asset local_path must be an absolute server path", 400)
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError):
        return _error("Registered CAD file is missing or cannot be resolved", 404)
    if not resolved.is_file() or not any(resolved.is_relative_to(root) for root in roots):
        return _error("Registered CAD file is outside the configured CAD asset roots", 403)
    if resolved.suffix.lower() not in {".step", ".stp"}:
        return _error("Only STEP files are supported by this native B-rep insertion path", 415)
    if resolved.stat().st_size > 150 * 1024 * 1024:
        return _error("CAD file exceeds the 150 MiB import limit", 413)

    from src.server.app import _ingest_file_bytes
    content = await asyncio.to_thread(resolved.read_bytes)
    if b"ISO-10303-21" not in content[:4096]:
        return _error("Registered file does not have a valid STEP header", 422)
    filename = f"{asset.get('component_name') or 'Component'}_{resolved.name}"
    return await _ingest_file_bytes(
        content, filename, upload_mode="import", mesh_quality="threaded",
        source_metadata={
            "asset_id": asset_id, "supplier": asset.get("source_provider"),
            "part_number": asset.get("source_part_number") or asset.get("manufacturer_part_number"),
            "license_status": license_status, "verification_status": verification_status,
        },
    )


@bp.post("/mcmaster/<part_number>/step")
async def insert_mcmaster_step(part_number: str):
    """Resolve one current API STEP option and import it via the authoritative OCCT path."""
    body = await request.get_json(silent=True) or {}
    option_id = str(body.get("option_id") or "")
    try:
        content, filename, option_label = await asyncio.to_thread(
            download_mcmaster_step, part_number, option_id
        )
    except McMasterAPIError as exc:
        return jsonify({"status": "error", "error": str(exc)}), exc.status

    # Lazy import avoids a module-initialization cycle: app.py registers this
    # blueprint before constructing the authoritative CADDocument. At request
    # time, the application module is fully initialized.
    from src.server.app import _ingest_file_bytes
    result = await _ingest_file_bytes(
        content, filename, upload_mode="import",
        mesh_quality="threaded",
        source_metadata={
            "supplier": "McMaster-Carr",
            "part_number": part_number,
            "cad_option": option_label,
        },
    )
    return result


def register_component_library_routes(app):
    app.register_blueprint(bp)



@bp.get("/components/<component_id>/easyeda")
async def api_component_library_easyeda(component_id: str):
    from pathlib import Path
    from src.component_library.easyeda_route import load_easyeda_payload

    repo = get_repository()
    from urllib.parse import unquote

    lookup = getattr(repo, "get_component", None) or getattr(repo, "get", None)
    candidates = [component_id, unquote(component_id)]
    if ":" in component_id:
        prefix, rest = component_id.split(":", 1)
        candidates.extend([rest, f"{prefix.lower()}:{rest}", f"{prefix.upper()}:{rest}"])

    item = None
    if callable(lookup):
        for cand in candidates:
            item = lookup(cand)
            if item:
                break

    if not item and hasattr(repo, "search"):
        want = {c.lower() for c in candidates}
        queries = [component_id] + ([component_id.split(":", 1)[1]] if ":" in component_id else [])
        for q in queries:
            try:
                res = repo.search(q=q, limit=25)
                rows = res.get("results") if isinstance(res, dict) else (res or [])
                for row in rows or []:
                    rd = row.to_dict() if hasattr(row, "to_dict") else (row if isinstance(row, dict) else {})
                    keys = {
                        str(rd.get(k) or "").lower()
                        for k in ("id", "component_id", "digikey_part_number", "mouser_part_number", "manufacturer_part_number", "name")
                    }
                    if keys & want:
                        item = row
                        break
                if item:
                    break
            except Exception:
                pass

    if not item:
        raw_root = (
            getattr(repo, "storage_root", None)
            or getattr(repo, "root_dir", None)
            or Path(getattr(repo, "db_path", "/home/jayson_tolleson/instance/component_library/components.sqlite3")).parent
        )
        storage_root = Path(raw_root)
        fallback_item = {
            "id": component_id,
            "name": component_id.split(":", 1)[-1],
            "manufacturer_part_number": component_id.split(":", 1)[-1],
            "source": "search_fallback",
        }
        payload = load_easyeda_payload(component_id, fallback_item, storage_root)
        if not str(payload.get("source", "")).startswith("cache:"):
            payload["source"] = "search_fallback"
        return jsonify(payload)

    item_dict = item.to_dict() if hasattr(item, "to_dict") else (dict(item) if isinstance(item, dict) else {})
    storage_root = Path(
        getattr(repo, "storage_root", None)
        or getattr(repo, "root_dir", None)
        or Path("/home/jayson_tolleson/GeoParametric3D/data/component_library")
    )
    payload = load_easyeda_payload(component_id, item_dict, storage_root)
    return jsonify(payload)


@bp.post("/components/<component_id>/proxy-step")
async def generate_component_proxy_step(component_id: str):
    body = await request.get_json(silent=True) or {}
    repo = get_repository()
    item = repo.get_component(component_id)
    if not item:
        return jsonify({"error": "Component not found"}), 404

    asset_meta = generate_proxy_step(
        component_id=component_id,
        item=item,
        storage_root=getattr(repo, "storage_root", Path("/var/lib/geoparametric3d/component_library")),
        dims_override=body.get("dimensions"),
    )
    saved = repo.add_asset(component_id, asset_meta)
    return jsonify({"component_id": component_id, "asset": saved}), 201
