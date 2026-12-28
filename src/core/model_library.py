"""Local model library indexer for EasyEDA/LCSC, TI SPICE, and vendor STEP CAD."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List


STEP_EXTS = {".step", ".stp", ".iges", ".igs"}
SPICE_EXTS = {".lib", ".sub", ".cir", ".mod", ".sp", ".spi"}


def ensure_library_dirs(lib_root: Path) -> Dict[str, Path]:
    lib_root = Path(lib_root)
    dirs = {
        "easyeda": lib_root / "easyeda",
        "spice": lib_root / "spice",
        "step": lib_root / "step",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs


def parse_spice_file(path: Path) -> Dict[str, Any]:
    """Extract .SUBCKT and .MODEL entries from a TI / vendor SPICE model file."""
    text = path.read_text(encoding="utf-8", errors="replace")
    subckts: List[Dict[str, Any]] = []
    models: List[Dict[str, str]] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("*"):
            continue
        m_sub = re.match(r"^\.subckt\s+(\S+)(?:\s+(.*))?$", s, re.IGNORECASE)
        if m_sub:
            name = m_sub.group(1)
            pins = [p for p in (m_sub.group(2) or "").split() if not p.startswith(";")]
            subckts.append({"name": name, "pin_count": len(pins), "pins": pins[:32]})
            continue
        m_mod = re.match(r"^\.model\s+(\S+)\s+(\S+)", s, re.IGNORECASE)
        if m_mod:
            models.append({"name": m_mod.group(1), "kind": m_mod.group(2)})
    return {
        "file": path.name,
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "subcircuits": subckts,
        "models": models,
    }


def parse_easyeda_footprint(path: Path) -> Dict[str, Any]:
    """Extract basic pad & metadata info from an EasyEDA / LCSC JSON footprint."""
    data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    head = data.get("head") or {}
    c_para = head.get("c_para") or {}
    shapes = data.get("shape") or []
    pads: List[Dict[str, Any]] = []
    for entry in shapes:
        if isinstance(entry, str) and entry.startswith("PAD~"):
            parts = entry.split("~")
            if len(parts) >= 9:
                try:
                    pads.append({
                        "shape": parts[1],
                        "x": float(parts[2]),
                        "y": float(parts[3]),
                        "w": float(parts[4]),
                        "h": float(parts[5]),
                        "number": parts[8],
                    })
                except ValueError:
                    continue
    return {
        "file": path.name,
        "path": str(path),
        "title": data.get("title") or head.get("title") or path.stem,
        "lcsc_part": c_para.get("Supplier Part") or c_para.get("LCSC") or "",
        "manufacturer_part": c_para.get("Manufacturer Part") or "",
        "pad_count": len(pads),
        "pads": pads[:128],
    }


def scan_library(lib_root: Path) -> Dict[str, Any]:
    dirs = ensure_library_dirs(lib_root)
    step_models: List[Dict[str, Any]] = []
    spice_models: List[Dict[str, Any]] = []
    easyeda_footprints: List[Dict[str, Any]] = []

    for f in sorted(dirs["step"].iterdir()):
        if f.is_file() and f.suffix.lower() in STEP_EXTS:
            step_models.append({
                "file": f.name,
                "path": str(f),
                "size_bytes": f.stat().st_size,
                "ext": f.suffix.lower(),
            })

    for f in sorted(dirs["spice"].iterdir()):
        if f.is_file() and f.suffix.lower() in SPICE_EXTS:
            try:
                spice_models.append(parse_spice_file(f))
            except Exception as exc:
                spice_models.append({"file": f.name, "path": str(f), "error": str(exc)})

    for f in sorted(dirs["easyeda"].iterdir()):
        if f.is_file() and f.suffix.lower() == ".json":
            try:
                easyeda_footprints.append(parse_easyeda_footprint(f))
            except Exception as exc:
                easyeda_footprints.append({"file": f.name, "path": str(f), "error": str(exc)})

    return {
        "library_root": str(lib_root),
        "directories": {k: str(v) for k, v in dirs.items()},
        "counts": {
            "step_models": len(step_models),
            "spice_models": len(spice_models),
            "easyeda_footprints": len(easyeda_footprints),
        },
        "step_models": step_models,
        "spice_models": spice_models,
        "easyeda_footprints": easyeda_footprints,
    }
