from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ProxyDimensions:
    shape: str  # "cylinder" | "box"
    outer_diameter_mm: float = 20.0
    inner_diameter_mm: float = 0.0
    length_mm: float = 15.0
    width_mm: float = 10.0
    height_mm: float = 5.0
    source: str = "fallback"

    def to_dict(self) -> dict[str, Any]:
        return {
            "shape": self.shape,
            "outer_diameter_mm": round(float(self.outer_diameter_mm), 4),
            "inner_diameter_mm": round(float(self.inner_diameter_mm), 4),
            "length_mm": round(float(self.length_mm), 4),
            "width_mm": round(float(self.width_mm), 4),
            "height_mm": round(float(self.height_mm), 4),
            "source": self.source,
        }


def _to_mm(val: str, unit: str | None) -> float | None:
    try:
        n = float(val)
    except (TypeError, ValueError):
        return None
    if n <= 0:
        return None
    u = (unit or "mm").strip().lower()
    if u in {"in", '"', "inch", "inches"}:
        return n * 25.4
    if u == "cm":
        return n * 10.0
    return n


def parse_proxy_dimensions(item: dict[str, Any]) -> ProxyDimensions:
    text = " ".join(
        str(x)
        for x in (
            item.get("name"),
            item.get("manufacturer_part_number"),
            item.get("mouser_part_number"),
            item.get("description"),
            item.get("category"),
            json.dumps(item.get("parameters") or item.get("specs") or {}, default=str),
        )
        if x
    )

    is_round = bool(
        re.search(
            r"\b(bearing|6004|608|620[0-9]|shaft|collar|bushing|spacer|bolt|screw|shcs|stud|rod|pipe|tube|washer|nut|cap(?:acitor)?)\b",
            text,
            re.I,
        )
    )

    m = re.search(
        r"(\d+(?:\.\d+)?)\s*(mm|cm|in|\")?\s*[x×]\s*(\d+(?:\.\d+)?)\s*(mm|cm|in|\")?\s*[x×]\s*(\d+(?:\.\d+)?)\s*(mm|cm|in|\")?",
        text,
        re.I,
    )
    if m:
        u = m.group(6) or m.group(4) or m.group(2) or "mm"
        a = _to_mm(m.group(1), m.group(2) or u)
        b = _to_mm(m.group(3), m.group(4) or u)
        c = _to_mm(m.group(5), m.group(6) or u)
        if a and b and c:
            if is_round:
                od = max(a, b)
                id_ = min(a, b)
                if id_ >= od * 0.95:
                    id_ = 0.0
                return ProxyDimensions(
                    shape="cylinder",
                    outer_diameter_mm=od,
                    inner_diameter_mm=id_,
                    length_mm=c,
                    source="parsed_3d",
                )
            return ProxyDimensions(
                shape="box",
                length_mm=a,
                width_mm=b,
                height_mm=c,
                source="parsed_3d",
            )

    presets: list[tuple[re.Pattern[str], ProxyDimensions]] = [
        (re.compile(r"\b6004\b", re.I), ProxyDimensions("cylinder", 42.0, 20.0, 12.0, source="known_part")),
        (re.compile(r"\b608\b", re.I), ProxyDimensions("cylinder", 22.0, 8.0, 7.0, source="known_part")),
        (re.compile(r"\bM4\b.*(SHCS|screw|bolt)", re.I), ProxyDimensions("cylinder", 7.0, 0.0, 16.0, source="package_default")),
        (re.compile(r"\bTO-?247\b", re.I), ProxyDimensions("box", length_mm=15.9, width_mm=5.0, height_mm=20.9, source="package_default")),
        (re.compile(r"\bTO-?263|D2PAK\b", re.I), ProxyDimensions("box", length_mm=10.2, width_mm=4.5, height_mm=15.2, source="package_default")),
        (re.compile(r"\bSOIC-?8\b", re.I), ProxyDimensions("box", length_mm=4.9, width_mm=1.75, height_mm=3.9, source="package_default")),
    ]
    for pat, dims in presets:
        if pat.search(text):
            return dims

    if is_round:
        return ProxyDimensions("cylinder", 20.0, 0.0, 15.0, source="fallback")
    return ProxyDimensions("box", length_mm=15.0, width_mm=10.0, height_mm=5.0, source="fallback")


def _build_ocp_shape(dims: ProxyDimensions):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut  # type: ignore
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder  # type: ignore

    if dims.shape == "cylinder":
        od = max(dims.outer_diameter_mm, 0.5)
        id_ = max(dims.inner_diameter_mm, 0.0)
        length = max(dims.length_mm, 0.5)
        solid = BRepPrimAPI_MakeCylinder(od / 2.0, length).Shape()
        if 0.0 < id_ < od:
            bore = BRepPrimAPI_MakeCylinder(id_ / 2.0, length * 1.02).Shape()
            solid = BRepAlgoAPI_Cut(solid, bore).Shape()
        return solid

    l = max(dims.length_mm, 0.5)
    w = max(dims.width_mm, 0.5)
    h = max(dims.height_mm, 0.5)
    return BRepPrimAPI_MakeBox(l, w, h).Shape()


def _export_step_and_meshes(dims: ProxyDimensions, base_path: Path) -> tuple[Path, Path | None, Path | None, str]:
    from OCP.BRepMesh import BRepMesh_IncrementalMesh  # type: ignore
    from OCP.IFSelect import IFSelect_RetDone  # type: ignore
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer  # type: ignore
    from OCP.StlAPI import StlAPI_Writer  # type: ignore

    shape = _build_ocp_shape(dims)

    step_path = base_path.with_suffix(".step")
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    status = writer.Write(str(step_path))
    if status != IFSelect_RetDone:
        raise RuntimeError(f"STEPControl_Writer failed with status={status}")

    stl_path: Path | None = base_path.with_suffix(".stl")
    glb_path: Path | None = base_path.with_suffix(".glb")
    try:
        BRepMesh_IncrementalMesh(shape, 0.25, False, 0.5, True).Perform()
        stl_writer = StlAPI_Writer()
        stl_writer.SetASCIIMode(False)
        if not stl_writer.Write(shape, str(stl_path)):
            stl_path = None
    except Exception:
        stl_path = None

    if stl_path and stl_path.exists():
        try:
            import trimesh  # type: ignore

            mesh = trimesh.load(str(stl_path), force="mesh")
            mesh.export(str(glb_path), file_type="glb")
        except Exception:
            glb_path = None
    else:
        glb_path = None

    return step_path, stl_path, glb_path, "ocp+trimesh"


def generate_proxy_step(
    component_id: str,
    item: dict[str, Any],
    storage_root: Path,
    dims_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    dims = parse_proxy_dimensions(item)
    if dims_override:
        dims = ProxyDimensions(
            shape=str(dims_override.get("shape") or dims.shape),
            outer_diameter_mm=float(dims_override.get("outer_diameter_mm", dims.outer_diameter_mm)),
            inner_diameter_mm=float(dims_override.get("inner_diameter_mm", dims.inner_diameter_mm)),
            length_mm=float(dims_override.get("length_mm", dims.length_mm)),
            width_mm=float(dims_override.get("width_mm", dims.width_mm)),
            height_mm=float(dims_override.get("height_mm", dims.height_mm)),
            source="override",
        )

    proxy_dir = Path(storage_root) / "approximate_proxies"
    proxy_dir.mkdir(parents=True, exist_ok=True)

    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", component_id or "part")
    digest = hashlib.sha256(json.dumps(dims.to_dict(), sort_keys=True).encode()).hexdigest()[:10]
    base_path = proxy_dir / f"{safe_id}_{dims.shape}_{digest}"

    step_path, stl_path, glb_path, backend = _export_step_and_meshes(dims, base_path)

    companion_files = {
        "stl": f"approximate_proxies/{stl_path.name}" if stl_path and stl_path.exists() else None,
        "glb": f"approximate_proxies/{glb_path.name}" if glb_path and glb_path.exists() else None,
    }

    return {
        "asset_type": "step",
        "file_path": str(step_path),
        "relative_path": f"approximate_proxies/{step_path.name}",
        "source_provider": "proxy_generator",
        "license_status": "unknown",
        "verification_status": "unverified",
        "provenance": {
            "proxy_approximate": True,
            "generator_backend": backend,
            "dimensions_mm": dims.to_dict(),
            "companion_proxies": companion_files,
        },
        "notes": f"Approximate {dims.shape} STEP placeholder ({dims.source}); not verified supplier CAD.",
    }
