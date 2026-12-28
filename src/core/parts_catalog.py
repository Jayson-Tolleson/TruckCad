"""Unified local Parts Catalog & CSV/BOM importer for GeoParametric3D.

Validates records against data/electrical/part_record.schema.json required keys:
part_id, category, name, electrical, provenance.
"""

from __future__ import annotations

import csv
import datetime as _dt
import io
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

DOMAINS = (
    "automotive",
    "ev",
    "residential",
    "industrial",
    "renewable_energy",
    "power_electronics",
    "general",
)

REQUIRED_KEYS = ("part_id", "category", "name", "electrical", "provenance")


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "part").strip().lower()).strip("_") or "part"


def _float_or_none(value: Any) -> Optional[float]:
    if value is None or str(value).strip() == "":
        return None
    try:
        cleaned = re.sub(r"[^0-9.+\-eE]", "", str(value))
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def _starter_records() -> List[Dict[str, Any]]:
    now = _now_iso()
    return [
        {
            "part_id": "starter_ev_lfp_280ah",
            "manufacturer": "Generic Prismatic LFP",
            "manufacturer_part_number": "LF280K-REF",
            "category": "battery_cell",
            "domain": "ev",
            "name": "Prismatic LFP Cell (280Ah Reference Envelope)",
            "datasheet_uri": "",
            "symbol_id": "battery_cell",
            "cad_model": "",
            "electrical": {"chemistry": "LFP", "nominal_v": 3.2, "capacity_ah": 280.0},
            "mechanical": {"dimensions_mm": [174.0, 72.0, 207.0]},
            "provenance": {"vendor": "Internal Starter", "sku": "LF280K-REF", "source": "starter", "imported_at": now},
        },
        {
            "part_id": "starter_ev_contactor_500a",
            "manufacturer": "Generic HV",
            "manufacturer_part_number": "HV-CONT-500A",
            "category": "protection",
            "domain": "ev",
            "name": "HV DC Contactor (500A Reference Envelope)",
            "datasheet_uri": "",
            "symbol_id": "relay",
            "cad_model": "",
            "electrical": {"max_voltage_v": 1000.0, "max_current_a": 500.0, "coil_v": 12.0},
            "mechanical": {"dimensions_mm": [80.0, 64.0, 78.0]},
            "provenance": {"vendor": "Internal Starter", "sku": "HV-CONT-500A", "source": "starter", "imported_at": now},
        },
        {
            "part_id": "starter_lcsc_esp32s3",
            "manufacturer": "Espressif",
            "manufacturer_part_number": "ESP32-S3-WROOM-1",
            "category": "mcu_module",
            "domain": "power_electronics",
            "name": "ESP32-S3-WROOM-1 Module (LCSC Template)",
            "datasheet_uri": "",
            "symbol_id": "ic",
            "cad_model": "",
            "electrical": {"logic_v": 3.3, "interface": "WiFi/BLE/SPI/CAN"},
            "mechanical": {"dimensions_mm": [25.5, 18.0, 3.1]},
            "provenance": {"vendor": "LCSC", "sku": "TEMPLATE", "source": "starter", "imported_at": now},
        },
        {
            "part_id": "starter_mcmaster_91290a",
            "manufacturer": "McMaster-Carr Template",
            "manufacturer_part_number": "SHCS-REF",
            "category": "fastener",
            "domain": "industrial",
            "name": "Socket Head Cap Screw (McMaster STEP Template)",
            "datasheet_uri": "",
            "symbol_id": "",
            "cad_model": "",
            "electrical": {},
            "mechanical": {"dimensions_mm": [16.0, 16.0, 40.0]},
            "provenance": {"vendor": "McMaster-Carr", "sku": "TEMPLATE", "source": "starter", "imported_at": now},
        },
        {
            "part_id": "starter_auto_wetclutch_plate",
            "manufacturer": "Drivetrain Template",
            "manufacturer_part_number": "WETCLUTCH-FRIC-REF",
            "category": "clutch",
            "domain": "automotive",
            "name": "Wet Clutch Friction Plate (Reference Envelope)",
            "datasheet_uri": "",
            "symbol_id": "",
            "cad_model": "",
            "electrical": {},
            "mechanical": {"dimensions_mm": [165.0, 165.0, 2.8]},
            "provenance": {"vendor": "Internal Starter", "sku": "WETCLUTCH-FRIC-REF", "source": "starter", "imported_at": now},
        },
    ]


class PartsCatalog:
    def __init__(self, store_path: Path) -> None:
        self.store_path = Path(store_path)
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.store_path.exists():
            self._write(_starter_records())

    def _read(self) -> List[Dict[str, Any]]:
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _write(self, records: List[Dict[str, Any]]) -> None:
        self.store_path.write_text(json.dumps(records, indent=2), encoding="utf-8")

    def validate_record(self, rec: Dict[str, Any]) -> Dict[str, Any]:
        for key in REQUIRED_KEYS:
            if key not in rec:
                raise ValueError(f"Part record missing required key: {key}")
        if not isinstance(rec["electrical"], dict):
            raise ValueError("electrical must be an object")
        if not isinstance(rec["provenance"], dict):
            raise ValueError("provenance must be an object")
        return rec

    def list_all(self) -> List[Dict[str, Any]]:
        return self._read()

    def get(self, part_id: str) -> Optional[Dict[str, Any]]:
        for rec in self._read():
            if rec.get("part_id") == part_id:
                return rec
        return None

    def search(
        self,
        domain: Optional[str] = None,
        vendor: Optional[str] = None,
        category: Optional[str] = None,
        query: str = "",
    ) -> List[Dict[str, Any]]:
        q = str(query or "").strip().lower()
        dom = str(domain or "").strip().lower()
        ven = str(vendor or "").strip().lower()
        cat = str(category or "").strip().lower()
        out = []
        for rec in self._read():
            if dom and dom != "all" and str(rec.get("domain", "")).lower() != dom:
                continue
            if ven and ven != "all" and ven not in str(rec.get("provenance", {}).get("vendor", "")).lower():
                continue
            if cat and cat != "all" and cat not in str(rec.get("category", "")).lower():
                continue
            if q:
                hay = " ".join([
                    str(rec.get("part_id", "")),
                    str(rec.get("name", "")),
                    str(rec.get("manufacturer", "")),
                    str(rec.get("manufacturer_part_number", "")),
                    str(rec.get("category", "")),
                    str(rec.get("provenance", {}).get("vendor", "")),
                    str(rec.get("provenance", {}).get("sku", "")),
                ]).lower()
                if q not in hay:
                    continue
            out.append(rec)
        return out

    def import_csv_text(
        self,
        csv_text: str,
        default_vendor: str = "CSV",
        default_domain: str = "general",
    ) -> Dict[str, Any]:
        if not csv_text or not csv_text.strip():
            raise ValueError("CSV text is empty.")
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        if not reader.fieldnames:
            raise ValueError("CSV header row is missing.")

        records = self._read()
        by_id = {r["part_id"]: i for i, r in enumerate(records) if "part_id" in r}
        imported = 0
        updated = 0
        now = _now_iso()

        def pick(row: Dict[str, Any], *keys: str) -> str:
            low = {str(k).strip().lower().replace(" ", "_"): (v or "").strip() for k, v in row.items() if k}
            for k in keys:
                if low.get(k):
                    return low[k]
            return ""

        for row in reader:
            vendor = pick(row, "vendor", "supplier") or default_vendor
            sku = pick(row, "sku", "lcsc_part", "lcsc_part_#", "mcmaster_part", "grainger_item", "item_#", "part_number", "part_id")
            mpn = pick(row, "manufacturer_part_number", "mpn", "mfr_part", "model") or sku
            mfr = pick(row, "manufacturer", "mfr", "brand")
            name = pick(row, "name", "description", "title", "comment") or mpn or sku
            if not name:
                continue
            category = pick(row, "category", "type", "group") or "component"
            domain = (pick(row, "domain") or default_domain).lower()
            if domain not in DOMAINS:
                domain = "general"

            lx = _float_or_none(pick(row, "length_mm", "dim_x_mm", "x_mm")) or 25.4
            ly = _float_or_none(pick(row, "width_mm", "dim_y_mm", "y_mm")) or 25.4
            lz = _float_or_none(pick(row, "height_mm", "thickness_mm", "dim_z_mm", "z_mm")) or 12.7

            elec: Dict[str, Any] = {}
            for ek, cols in (
                ("voltage_v", ("voltage_v", "voltage", "max_voltage_v")),
                ("current_a", ("current_a", "current", "max_current_a")),
                ("value", ("value", "rating", "resistance", "capacitance")),
            ):
                val = pick(row, *cols)
                if val:
                    elec[ek] = val

            pid = _slug(f"{vendor}_{sku or mpn or name}")
            rec = self.validate_record({
                "part_id": pid,
                "manufacturer": mfr,
                "manufacturer_part_number": mpn,
                "category": category,
                "domain": domain,
                "name": name,
                "datasheet_uri": pick(row, "datasheet_uri", "datasheet_url", "datasheet"),
                "symbol_id": pick(row, "symbol_id", "footprint"),
                "cad_model": pick(row, "cad_model", "step_path", "stl_path", "model_path"),
                "electrical": elec,
                "mechanical": {"dimensions_mm": [max(0.1, lx), max(0.1, ly), max(0.1, lz)]},
                "provenance": {
                    "vendor": vendor,
                    "sku": sku,
                    "url": pick(row, "url", "product_url"),
                    "source": "csv_import",
                    "imported_at": now,
                },
            })
            if pid in by_id:
                records[by_id[pid]] = rec
                updated += 1
            else:
                by_id[pid] = len(records)
                records.append(rec)
                imported += 1

        self._write(records)
        return {"imported": imported, "updated": updated, "total": len(records)}
