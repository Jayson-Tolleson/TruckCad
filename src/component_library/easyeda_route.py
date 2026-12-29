from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

MIL_TO_MM = 0.0254


def parse_easyeda_pads(raw_obj: dict[str, Any]) -> list[dict[str, Any]]:
    pads: list[dict[str, Any]] = []

    existing = raw_obj.get("pads")
    if isinstance(existing, list) and existing:
        for i, p in enumerate(existing):
            if not isinstance(p, dict):
                continue
            num = p.get("number")
            if num is None:
                num = p.get("pin")
            if num is None:
                num = i + 1
            pads.append({
                "number": str(num),
                "x_mm": round(float(p.get("x_mm", p.get("x", 0.0)) or 0.0), 4),
                "y_mm": round(float(p.get("y_mm", p.get("y", 0.0)) or 0.0), 4),
                "radius_mm": round(float(p.get("radius_mm", 0.6) or 0.6), 4),
                "layer": str(p.get("layer", "top")),
            })
        return pads

    shapes = (
        raw_obj.get("shape")
        or (raw_obj.get("easyeda") or {}).get("shape")
        or (raw_obj.get("footprint") or {}).get("shape")
        or []
    )
    if not isinstance(shapes, list):
        return pads

    for idx, entry in enumerate(shapes):
        if not isinstance(entry, str) or not entry.startswith("PAD~"):
            continue
        parts = entry.split("~")
        try:
            x_mil = float(parts[3])
            y_mil = float(parts[4])
        except (IndexError, ValueError):
            continue
        try:
            d_mil = float(parts[5]) if len(parts) > 5 and parts[5] else 45.0
        except ValueError:
            d_mil = 45.0

        layer_id = parts[1] if len(parts) > 1 else "1"
        pads.append({
            "number": parts[2] or str(idx + 1),
            "x_mm": round(x_mil * MIL_TO_MM, 4),
            "y_mm": round(y_mil * MIL_TO_MM, 4),
            "radius_mm": round((d_mil * MIL_TO_MM) * 0.5, 4),
            "layer": "bottom" if layer_id == "2" else "top",
        })
    return pads


def load_easyeda_payload(component_id: str, item: dict[str, Any], storage_root: Path) -> dict[str, Any]:
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", component_id or "part")
    cache_candidates = [
        Path(storage_root) / "easyeda_cache" / f"{safe_id}.json",
        Path(storage_root) / "easyeda" / f"{safe_id}.json",
    ]

    disk_doc: dict[str, Any] | None = None
    source = "catalog_inline"
    for cand in cache_candidates:
        if cand.is_file():
            disk_doc = json.loads(cand.read_text(encoding="utf-8"))
            source = f"cache:{cand.name}"
            break

    raw_doc = disk_doc or item.get("easyeda_json") or item.get("easyeda") or item.get("footprint") or item
    pads = parse_easyeda_pads(raw_doc if isinstance(raw_doc, dict) else {})

    c_para = raw_doc.get("c_para") if isinstance(raw_doc, dict) and isinstance(raw_doc.get("c_para"), dict) else {}
    model_3d = (
        c_para.get("Model_3D")
        or (raw_doc.get("model_3d") if isinstance(raw_doc, dict) else None)
        or item.get("model_3d")
    )

    doc_type = None
    if isinstance(raw_doc, dict):
        doc_type = raw_doc.get("docType") or (raw_doc.get("head") or {}).get("docType")

    return {
        "component_id": component_id,
        "format": f"easyeda_doctype_{doc_type}" if doc_type is not None else "catalog_ecad",
        "source": source,
        "name": (raw_doc.get("title") if isinstance(raw_doc, dict) else None)
        or item.get("name")
        or item.get("manufacturer_part_number")
        or component_id,
        "mpn": c_para.get("Supplier Part") or item.get("manufacturer_part_number") or "",
        "pads": pads,
        "model_3d": model_3d,
    }
