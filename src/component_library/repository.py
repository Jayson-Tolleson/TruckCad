from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


SUPPLIERS = {
    "mouser": {"label": "Mouser", "env": ("MOUSER_API_KEY",), "adapter": "mouser"},
    "digikey": {"label": "DigiKey", "env": ("DIGIKEY_CLIENT_ID", "DIGIKEY_CLIENT_SECRET"), "adapter": "digikey"},
    "lcsc": {"label": "LCSC", "env": ("LCSC_API_KEY", "LCSC_API_SECRET"), "adapter": "lcsc"},
    "mcmaster": {"label": "McMaster-Carr", "env": ("MCMASTER_API_USERNAME", "MCMASTER_API_PASSWORD", "MCMASTER_PFX_PATH", "MCMASTER_PFX_PASSWORD", "MCMASTER_API_INTERNAL_USE_AUTHORIZED", "MCMASTER_API_PRODUCT_INTEGRATION_AUTHORIZED", "MCMASTER_CAD_DISPLAY_AUTHORIZED"), "adapter": "mcmaster"},
    "grainger": {"label": "Grainger", "env": (), "adapter": "grainger"},
    "misumi": {"label": "MISUMI", "env": (), "adapter": "misumi"},
    "traceparts": {"label": "TraceParts", "env": (), "adapter": "traceparts"},
}

CATEGORIES = [
    "semiconductors", "passive_components", "connectors", "pcb_components",
    "electrical_protection", "industrial_automation", "mechanical_hardware",
    "bearings_motion", "fasteners", "pneumatics_hydraulics", "other",
]
ASSET_TYPES = {"photograph", "technical_drawing", "datasheet", "step", "stl", "obj", "glb", "gltf", "footprint", "symbol", "spice", "other"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_part_number(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def _safe_http_url(value: Any) -> str | None:
    if value in (None, ""):
        return None
    parsed = urlparse(str(value).strip())
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Asset source URLs must use HTTPS")
    return parsed.geturl()


class ComponentRepository:
    def __init__(self, db_path: str | os.PathLike | None = None):
        default = Path(__file__).resolve().parents[2] / "instance" / "component_library" / "components.sqlite3"
        self.db_path = Path(db_path or os.environ.get("GP3D_COMPONENT_LIBRARY_DB", default))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _initialize(self):
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS components (
                    component_id TEXT PRIMARY KEY,
                    manufacturer TEXT,
                    manufacturer_part_number TEXT,
                    normalized_mpn TEXT NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    record_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_components_mpn ON components(normalized_mpn);
                CREATE INDEX IF NOT EXISTS idx_components_category ON components(category);
                CREATE TABLE IF NOT EXISTS assets (
                    asset_id TEXT PRIMARY KEY,
                    component_id TEXT NOT NULL REFERENCES components(component_id) ON DELETE CASCADE,
                    asset_type TEXT NOT NULL,
                    source_provider TEXT NOT NULL DEFAULT 'user',
                    source_url TEXT,
                    source_part_number TEXT,
                    license_status TEXT NOT NULL DEFAULT 'unknown',
                    verification_status TEXT NOT NULL DEFAULT 'unverified',
                    content_hash TEXT,
                    local_path TEXT,
                    retrieved_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_assets_component ON assets(component_id);
            """)

    def provider_status(self) -> list[dict[str, Any]]:
        rows = []
        for key, spec in SUPPLIERS.items():
            required = spec["env"]
            if key == "mcmaster":
                # Share the adapter's fail-closed authorization state with the UI.
                from .mcmaster_adapter import get_mcmaster_adapter_status
                mc = get_mcmaster_adapter_status()
                configured = bool(mc["provider_status"].get("api_ready"))
                status = str(mc.get("state") or "not_configured")
                note = str(mc.get("detail") or "McMaster API is not enabled.")
            elif key == "lcsc":
                from .lcsc_adapter import get_lcsc_adapter_status
                lc = get_lcsc_adapter_status()
                configured = bool(lc["provider_status"].get("api_ready"))
                status = str(lc.get("state") or "credentials_pending")
                note = str(lc.get("detail") or "LCSC API is not enabled.")
            else:
                configured = bool(required) and all(os.environ.get(k) for k in required)
                status = "credentials_configured_adapter_pending" if configured else "not_configured"
                note = "Adapter is not enabled in this build; credentials alone do not establish a live connection." if configured else "Connect through an approved supplier API integration to enable live catalog access."
            rows.append({
                "id": key,
                "name": spec["label"],
                "configured": configured,
                "status": status,
                "capabilities": ["catalog_search", "product_images", "datasheets", "cad_assets", "offers"],
                "note": note,
            })
        rows.insert(0, {"id": "local", "name": "Local component library", "configured": True, "status": "ready", "capabilities": ["catalog_search", "asset_provenance", "acquisition"]})
        return rows

    def create_component(self, data: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Component record must be an object")
        name = str(data.get("name") or data.get("manufacturer_part_number") or "").strip()[:200]
        if not name:
            raise ValueError("Component name or manufacturer part number is required")
        category = str(data.get("category") or "other").strip().lower()
        if category not in CATEGORIES:
            raise ValueError(f"Unsupported component category: {category}")
        manufacturer = str(data.get("manufacturer") or "").strip()[:200] or None
        mpn = str(data.get("manufacturer_part_number") or "").strip()[:200] or None
        component_id = str(data.get("component_id") or f"cmp_{uuid.uuid4().hex}")[:100]
        now = utc_now()
        record = {
            "component_id": component_id,
            "manufacturer": manufacturer,
            "manufacturer_part_number": mpn,
            "name": name,
            "category": category,
            "description": str(data.get("description") or "")[:2000],
            "electrical": data.get("electrical") if isinstance(data.get("electrical"), dict) else {},
            "mechanical": data.get("mechanical") if isinstance(data.get("mechanical"), dict) else {},
            "pins": data.get("pins") if isinstance(data.get("pins"), list) else [],
            "supplier_offers": data.get("supplier_offers") if isinstance(data.get("supplier_offers"), list) else [],
            "provenance": data.get("provenance") if isinstance(data.get("provenance"), dict) else {"source_type": "user_defined"},
            "verification": data.get("verification") if isinstance(data.get("verification"), dict) else {"status": "unverified"},
            "created_at": now,
            "updated_at": now,
        }
        normalized = normalize_part_number(mpn or name)
        with self._connect() as db:
            # A manufacturer + MPN identifies one component. Re-acquisition updates
            # its record rather than creating duplicate catalog identities.
            existing = None
            if mpn:
                existing = db.execute(
                    "SELECT component_id,record_json FROM components WHERE normalized_mpn=? AND lower(coalesce(manufacturer,''))=lower(coalesce(?,'')) LIMIT 1",
                    (normalized, manufacturer),
                ).fetchone()
            if existing:
                prior = json.loads(existing["record_json"])
                prior["description"] = record["description"] or prior.get("description", "")
                prior["electrical"].update(record["electrical"])
                prior["mechanical"].update(record["mechanical"])
                prior["pins"] = record["pins"] or prior.get("pins", [])
                prior["supplier_offers"] = prior.get("supplier_offers", []) + [
                    offer for offer in record["supplier_offers"] if offer not in prior.get("supplier_offers", [])
                ]
                prior["updated_at"] = now
                db.execute("UPDATE components SET record_json=?,description=?,updated_at=? WHERE component_id=?",
                           (json.dumps(prior, allow_nan=False), prior["description"], now, existing["component_id"]))
                return prior
            db.execute("""INSERT INTO components
                (component_id,manufacturer,manufacturer_part_number,normalized_mpn,name,category,description,record_json,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)""", (
                component_id, manufacturer, mpn, normalized, name,
                category, record["description"], json.dumps(record, allow_nan=False), now, now,
            ))
        return record

    def add_asset(self, component_id: str, data: dict[str, Any]) -> dict[str, Any]:
        asset_type = str(data.get("asset_type") or "other").lower()
        if asset_type not in ASSET_TYPES:
            raise ValueError(f"Unsupported asset type: {asset_type}")
        source_url = _safe_http_url(data.get("source_url"))
        provider = str(data.get("source_provider") or "user")[:80]
        license_status = str(data.get("license_status") or "unknown")[:80]
        verification = str(data.get("verification_status") or "unverified")[:80]
        asset_id = f"ast_{uuid.uuid4().hex}"
        retrieved = utc_now()
        metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
        with self._connect() as db:
            if not db.execute("SELECT 1 FROM components WHERE component_id=?", (component_id,)).fetchone():
                raise KeyError("Component not found")
            db.execute("""INSERT INTO assets
                (asset_id,component_id,asset_type,source_provider,source_url,source_part_number,license_status,verification_status,content_hash,local_path,retrieved_at,metadata_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", (
                asset_id, component_id, asset_type, provider, source_url,
                str(data.get("source_part_number") or "")[:200] or None,
                license_status, verification, str(data.get("content_hash") or "")[:128] or None,
                str(data.get("local_path") or "")[:500] or None, retrieved,
                json.dumps(metadata, allow_nan=False),
            ))
        return {"asset_id": asset_id, "component_id": component_id, "asset_type": asset_type,
                "source_provider": provider, "source_url": source_url, "license_status": license_status,
                "verification_status": verification, "content_hash": data.get("content_hash"),
                "local_path": data.get("local_path"), "retrieved_at": retrieved, "metadata": metadata}

    def get_component(self, component_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT record_json FROM components WHERE component_id=?", (component_id,)).fetchone()
            if not row:
                return None
            record = json.loads(row["record_json"])
            record["assets"] = [self._asset_dict(a) for a in db.execute("SELECT * FROM assets WHERE component_id=? ORDER BY retrieved_at", (component_id,)).fetchall()]
            return record

    def get_asset(self, asset_id: str) -> dict[str, Any] | None:
        """Return one registered CAD asset with its owning component metadata."""
        with self._connect() as db:
            row = db.execute(
                "SELECT a.*, c.name AS component_name, c.manufacturer, c.manufacturer_part_number "
                "FROM assets a JOIN components c ON c.component_id=a.component_id WHERE a.asset_id=?",
                (str(asset_id),),
            ).fetchone()
            if not row:
                return None
            asset = self._asset_dict(row)
            asset["component_name"] = row["component_name"]
            asset["manufacturer"] = row["manufacturer"]
            asset["manufacturer_part_number"] = row["manufacturer_part_number"]
            return asset

    @staticmethod
    def _asset_dict(row):
        return {"asset_id": row["asset_id"], "component_id": row["component_id"], "asset_type": row["asset_type"],
                "source_provider": row["source_provider"], "source_url": row["source_url"],
                "source_part_number": row["source_part_number"], "license_status": row["license_status"],
                "verification_status": row["verification_status"], "content_hash": row["content_hash"],
                "local_path": row["local_path"], "retrieved_at": row["retrieved_at"],
                "metadata": json.loads(row["metadata_json"])}

    def search(self, query: str = "", category: str = "All components", supplier: str = "All suppliers", limit: int = 60) -> list[dict[str, Any]]:
        query = str(query or "").strip()[:200]
        normalized = normalize_part_number(query)
        limit = max(1, min(int(limit), 100))
        clauses, params = [], []
        if category and category != "All components":
            cat = str(category).lower().replace(" ", "_")
            if cat not in CATEGORIES:
                raise ValueError("Unsupported category filter")
            clauses.append("category=?"); params.append(cat)
        if query:
            clauses.append("(normalized_mpn LIKE ? OR lower(name) LIKE ? OR lower(manufacturer) LIKE ? OR lower(description) LIKE ?)")
            params.extend([f"%{normalized}%", f"%{query.lower()}%", f"%{query.lower()}%", f"%{query.lower()}%"])
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._connect() as db:
            rows = db.execute(f"SELECT * FROM components{where} ORDER BY CASE WHEN normalized_mpn=? THEN 0 ELSE 1 END, name LIMIT ?", (*params, normalized, limit)).fetchall()
            out = []
            for row in rows:
                record = json.loads(row["record_json"])
                assets = [self._asset_dict(a) for a in db.execute("SELECT * FROM assets WHERE component_id=?", (row["component_id"],)).fetchall()]
                record["assets"] = assets
                record["image_assets"] = [a for a in assets if a["asset_type"] == "photograph"]
                record["cad_assets"] = [a for a in assets if a["asset_type"] in {"step", "stl", "obj", "glb", "gltf"}]
                record["supplier_offers"] = [o for o in record.get("supplier_offers", []) if supplier == "All suppliers" or str(o.get("supplier", "")).lower() == supplier.lower()]
                if supplier in {"All suppliers", "local"} or record["supplier_offers"]:
                    out.append(record)
            return out


_repository: ComponentRepository | None = None

def get_repository() -> ComponentRepository:
    global _repository
    if _repository is None:
        _repository = ComponentRepository()
    return _repository
