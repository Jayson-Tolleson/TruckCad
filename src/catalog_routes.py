from __future__ import annotations

from pathlib import Path

from quart import Blueprint, jsonify, request

from src.core.parts_catalog import PartsCatalog
from src.catalog_service import CatalogService

catalog_bp = Blueprint("legacy_catalog", __name__)

PARTS_FILE = (
    Path(__file__).resolve().parents[1]
    / "data" / "electrical" / "catalog.json"
)


def _parts_catalog() -> PartsCatalog:
    return PartsCatalog(PARTS_FILE)


@catalog_bp.get("/api/digikey/status")
async def digikey_status():
    return jsonify(CatalogService().status())


@catalog_bp.get("/api/digikey/search")
async def digikey_search():
    query = request.args.get("q", "").strip()
    try:
        limit = max(1, min(int(request.args.get("limit", "20")), 50))
    except ValueError:
        limit = 20

    if not query:
        return jsonify({"results": [], "source": "digikey_sandbox"})

    service = CatalogService()
    if not service.enabled:
        return jsonify({
            "results": [],
            "source": "digikey_sandbox",
            "error": {"message": "DigiKey integration is disabled."},
        }), 503

    result = service.search(query, limit)
    status = 502 if result.get("error") else 200
    return jsonify(result), status


@catalog_bp.get("/api/parts")
async def parts_list():
    return jsonify({"parts": _parts_catalog().list_all()})


@catalog_bp.get("/api/parts/search")
async def parts_search():
    catalog = _parts_catalog()
    return jsonify({
        "parts": catalog.search(
            domain=request.args.get("domain"),
            vendor=request.args.get("vendor"),
            category=request.args.get("category"),
            query=request.args.get("q", ""),
        )
    })


@catalog_bp.get("/api/parts/<part_id>")
async def parts_get(part_id: str):
    record = _parts_catalog().get(part_id)
    if record is None:
        return jsonify({"error": "Part not found."}), 404
    return jsonify(record)


@catalog_bp.post("/api/parts/import")
async def parts_import():
    payload = await request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Expected a JSON request body."}), 400

    csv_text = payload.get("csv_text", "")
    if not isinstance(csv_text, str):
        return jsonify({"error": "csv_text must be a string."}), 400

    try:
        result = _parts_catalog().import_csv_text(
            csv_text,
            default_vendor=str(payload.get("vendor") or "CSV"),
            default_domain=str(payload.get("domain") or "general"),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(result)
