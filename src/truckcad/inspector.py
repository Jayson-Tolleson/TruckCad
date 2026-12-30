from __future__ import annotations

from pathlib import Path
from typing import Any, Dict


def inspect_step(path: str | Path) -> Dict[str, Any]:
    """Inspect a STEP B-rep without modifying or exporting the source file."""
    import cadquery as cq
    from OCP.BRepCheck import BRepCheck_Analyzer

    source = Path(path)
    workplane = cq.importers.importStep(str(source))
    shape = workplane.val()
    if shape is None or shape.isNull():
        raise RuntimeError("OpenCascade returned a null shape")

    bbox = shape.BoundingBox()
    surface_types: Dict[str, int] = {}
    for face in shape.Faces():
        kind = str(face.geomType()).upper()
        surface_types[kind] = surface_types.get(kind, 0) + 1

    solid_count = len(shape.Solids())
    volume = float(shape.Volume()) if solid_count else None
    area = float(shape.Area())
    validity = bool(BRepCheck_Analyzer(shape.wrapped, True).IsValid())
    try:
        shell_count = len(shape.Shells())
    except Exception:
        shell_count = 0

    return {
        "filename": source.name,
        "source_bytes": source.stat().st_size,
        "source_mib": round(source.stat().st_size / (1024 * 1024), 3),
        "solid_count": solid_count,
        "shell_count": shell_count,
        "face_count": len(shape.Faces()),
        "edge_count": len(shape.Edges()),
        "vertex_count": len(shape.Vertices()),
        "surface_types": surface_types,
        "volume_mm3": volume,
        "surface_area_mm2": area,
        "bounding_box_mm": {
            "min": [float(bbox.xmin), float(bbox.ymin), float(bbox.zmin)],
            "max": [float(bbox.xmax), float(bbox.ymax), float(bbox.zmax)],
            "size": [float(bbox.xlen), float(bbox.ylen), float(bbox.zlen)],
        },
        "valid_brep": validity,
        "inspection_method": "CadQuery/OpenCascade B-rep inspection; source untouched",
    }


def inspect_source(path: str | Path) -> Dict[str, Any]:
    source = Path(path)
    ext = source.suffix.lower()
    if ext in {".step", ".stp"}:
        return inspect_step(source)
    return {
        "filename": source.name,
        "source_bytes": source.stat().st_size,
        "source_mib": round(source.stat().st_size / (1024 * 1024), 3),
        "source_extension": ext,
        "inspection_method": "File-level inspection only; geometric B-rep inspection is available for STEP/STP",
    }
