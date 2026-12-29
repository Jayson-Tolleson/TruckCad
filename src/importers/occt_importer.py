import math
import os
import tempfile
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from src.core.header import XBFHeader
from src.core.protocol import AttributeMask, CommandID, FormatType
from src.importers.base import BaseImporter, ImportResult, PlanarLoop


def _load_occt_bindings() -> Tuple[str, Dict[str, Any]]:
    """
    Loads OpenCASCADE Python bindings, preferring OCC.Core (pythonocc-core)
    and seamlessly falling back to OCP (cadquery-ocp 7.x / 8.x).
    """
    try:
        from OCC.Core.STEPControl import STEPControl_Reader, STEPControl_Writer, STEPControl_AsIs
        from OCC.Core.IGESControl import IGESControl_Reader
        from OCC.Core.IFSelect import IFSelect_RetDone
        from OCC.Core.BRepMesh import BRepMesh_IncrementalMesh
        from OCC.Core.TopExp import TopExp_Explorer
        from OCC.Core.TopAbs import TopAbs_FACE, TopAbs_WIRE, TopAbs_REVERSED
        from OCC.Core.TopoDS import topods
        from OCC.Core.BRep import BRep_Tool
        from OCC.Core.BRepAdaptor import BRepAdaptor_Surface
        from OCC.Core.GeomAbs import GeomAbs_Plane
        from OCC.Core.Bnd import Bnd_Box
        from OCC.Core.BRepBndLib import brepbndlib
        from OCC.Core.GProp import GProp_GProps
        from OCC.Core.BRepGProp import brepgprop
        from OCC.Core.BRepTools import BRepTools_WireExplorer
        from OCC.Core.TopLoc import TopLoc_Location

        return "OCC.Core", {
            "STEPControl_Reader": STEPControl_Reader,
            "STEPControl_Writer": STEPControl_Writer,
            "STEPControl_AsIs": STEPControl_AsIs,
            "IGESControl_Reader": IGESControl_Reader,
            "IFSelect_RetDone": IFSelect_RetDone,
            "BRepMesh_IncrementalMesh": BRepMesh_IncrementalMesh,
            "TopExp_Explorer": TopExp_Explorer,
            "TopAbs_FACE": TopAbs_FACE,
            "TopAbs_WIRE": TopAbs_WIRE,
            "TopAbs_REVERSED": TopAbs_REVERSED,
            "as_face": topods.Face,
            "as_wire": topods.Wire,
            "BRep_Tool": BRep_Tool,
            "triangulation": BRep_Tool.Triangulation,
            "pnt": BRep_Tool.Pnt,
            "BRepAdaptor_Surface": BRepAdaptor_Surface,
            "GeomAbs_Plane": GeomAbs_Plane,
            "Bnd_Box": Bnd_Box,
            "bnd_add": brepbndlib.Add,
            "GProp_GProps": GProp_GProps,
            "volume_props": brepgprop.VolumeProperties,
            "surface_props": brepgprop.SurfaceProperties,
            "BRepTools_WireExplorer": BRepTools_WireExplorer,
            "TopLoc_Location": TopLoc_Location,
        }
    except ImportError:
        pass

    from OCP.STEPControl import STEPControl_Reader, STEPControl_Writer, STEPControl_AsIs
    from OCP.IGESControl import IGESControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE, TopAbs_WIRE, TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.TopLoc import TopLoc_Location

    as_face = getattr(TopoDS, "Face_s", None) or getattr(TopoDS, "Face")
    as_wire = getattr(TopoDS, "Wire_s", None) or getattr(TopoDS, "Wire")
    tri_fn = getattr(BRep_Tool, "Triangulation_s", None) or getattr(BRep_Tool, "Triangulation")
    pnt_fn = getattr(BRep_Tool, "Pnt_s", None) or getattr(BRep_Tool, "Pnt")
    bnd_add = getattr(BRepBndLib, "Add_s", None) or getattr(BRepBndLib, "Add")
    vol_fn = getattr(BRepGProp, "VolumeProperties_s", None) or getattr(BRepGProp, "VolumeProperties")
    surf_fn = getattr(BRepGProp, "SurfaceProperties_s", None) or getattr(BRepGProp, "SurfaceProperties")

    return "OCP", {
        "STEPControl_Reader": STEPControl_Reader,
        "STEPControl_Writer": STEPControl_Writer,
        "STEPControl_AsIs": STEPControl_AsIs,
        "IGESControl_Reader": IGESControl_Reader,
        "IFSelect_RetDone": IFSelect_RetDone,
        "BRepMesh_IncrementalMesh": BRepMesh_IncrementalMesh,
        "TopExp_Explorer": TopExp_Explorer,
        "TopAbs_FACE": TopAbs_FACE,
        "TopAbs_WIRE": TopAbs_WIRE,
        "TopAbs_REVERSED": TopAbs_REVERSED,
        "as_face": as_face,
        "as_wire": as_wire,
        "BRep_Tool": BRep_Tool,
        "triangulation": tri_fn,
        "pnt": pnt_fn,
        "BRepAdaptor_Surface": BRepAdaptor_Surface,
        "GeomAbs_Plane": GeomAbs_Plane,
        "Bnd_Box": Bnd_Box,
        "bnd_add": bnd_add,
        "GProp_GProps": GProp_GProps,
        "volume_props": vol_fn,
        "surface_props": surf_fn,
        "BRepTools_WireExplorer": BRepTools_WireExplorer,
        "TopLoc_Location": TopLoc_Location,
    }


def _get_bbox_limits(bbox: Any) -> Tuple[float, float, float, float, float, float]:
    """Read bounding-box corners without the fragile Bnd_Box.Get() conversion."""
    if bbox.IsVoid():
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    cmin = bbox.CornerMin()
    cmax = bbox.CornerMax()
    return (float(cmin.X()), float(cmin.Y()), float(cmin.Z()),
            float(cmax.X()), float(cmax.Y()), float(cmax.Z()))


def export_shape_to_step_bytes(shape: Any, progress_cb: Any = None) -> bytes:
    """Exports an OpenCASCADE TopoDS_Shape to STEP ISO-10303-21 bytes."""
    def _report(stage: str, detail: str = "", pct: int = 0):
        if callable(progress_cb):
            try:
                progress_cb(stage, detail, int(max(0, min(100, pct))))
            except Exception:
                pass

    _report("Initializing STEP writer", "Loading OpenCASCADE STEPControl_Writer", 20)
    _, occ = _load_occt_bindings()
    writer = occ["STEPControl_Writer"]()
    _report("Transferring B-Rep to STEP", "Converting topology entities", 50)
    writer.Transfer(shape, occ["STEPControl_AsIs"])
    with tempfile.NamedTemporaryFile(suffix=".step", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        _report("Writing ISO-10303-21 STEP file", "Serializing to temporary file", 80)
        status = writer.Write(tmp_path)
        if status != occ["IFSelect_RetDone"]:
            raise RuntimeError(f"STEPControl_Writer failed with status {status}")
        with open(tmp_path, "rb") as f:
            out = f.read()
        _report("STEP file ready", f"{len(out)/1048576:.2f} MB generated", 96)
        return out
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def _write_step_ap242_tessellated(vertices: np.ndarray, indices: np.ndarray, name: str = "GeoParametric3D_Mesh", progress_cb: Any = None, ngon_faces: Optional[List[Dict[str, Any]]] = None) -> bytes:
    """
    FreeCAD/OCCT-compatible ISO-10303-21 SHELL_BASED_SURFACE_MODEL writer
    backed by write_step_ap242_to_file().
    """
    with tempfile.NamedTemporaryFile(suffix=".step", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        write_step_ap242_to_file(vertices, indices, tmp_path, name=name, progress_cb=progress_cb, ngon_faces=ngon_faces)
        with open(tmp_path, "rb") as f:
            return f.read()
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def build_step_from_mesh(vertices: np.ndarray, indices: np.ndarray, max_tris: int = 2500000, brep_face_cap: int = 150000, progress_cb: Any = None) -> bytes:
    """
    Converts a triangulated mesh (vertices N x 8, indices M) to STEP bytes using
    N-gon coplanar face dissolution first:
    1. Dissolves coplanar triangles (welding STL vertices + plane offset bucketing)
       into multi-sided outer polygons with inner hole loops.
    2. Builds exact OpenCASCADE B-Rep planar faces (with inner hole wires) and
       exports via STEPControl_Writer.
    3. Falls back to compact ISO-10303-21 AP242 TRIANGULATED_FACE_SET only when
       dissolved non-coplanar face count exceeds brep_face_cap.
    """
    from src.core.sdf import dissolve_coplanar_triangles

    def _report(stage: str, detail: str = "", pct: int = 0):
        if callable(progress_cb):
            try:
                progress_cb(stage, detail, int(max(0, min(100, pct))))
            except Exception:
                pass

    tris = indices.reshape((-1, 3)) if len(indices) >= 3 else np.arange(len(vertices) - (len(vertices) % 3), dtype=np.uint32).reshape((-1, 3))
    num_tris = len(tris)
    if num_tris > max_tris:
        raise ValueError(
            f"Mesh has {num_tris:,} triangles, exceeding the {max_tris:,} triangle STEP export limit. Decimate first or export as STL/OBJ/XBF."
        )

    from src.core.primitive_fitter import detect_analytical_primitives

    _report("Analyzing mesh for STEP export", f"{len(vertices):,} vertices, {num_tris:,} triangles", 5)

    def _prim_cb(stage, detail, pct):
        _report(stage, detail, 6 + int(0.20 * max(0, min(100, pct))))

    fitted_primitives, remaining_tris = detect_analytical_primitives(vertices, tris, progress_cb=_prim_cb)

    def _dissolve_cb(stage, detail, pct):
        mapped = 28 + int(0.27 * max(0, min(100, pct)))
        _report(stage, detail, mapped)

    ngon_faces = dissolve_coplanar_triangles(vertices, remaining_tris, progress_cb=_dissolve_cb) if len(remaining_tris) > 0 else []
    if not ngon_faces or len(ngon_faces) > brep_face_cap:
        if num_tris > brep_face_cap:
            _report("Switching to AP242 tessellated STEP", f"{len(ngon_faces):,} faces exceed {brep_face_cap:,} B-Rep cap", 58)
            return _write_step_ap242_tessellated(vertices, indices, progress_cb=progress_cb)

    backend, occ = _load_occt_bindings()
    if backend == "OCC.Core":
        from OCC.Core.gp import gp_Pnt, gp_Dir, gp_Pln
        from OCC.Core.BRep import BRep_Builder
        from OCC.Core.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
        from OCC.Core.TopoDS import TopoDS_Compound
    else:
        from OCP.gp import gp_Pnt, gp_Dir, gp_Pln
        from OCP.BRep import BRep_Builder
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
        from OCP.TopoDS import TopoDS_Compound

    def _make_wire_from_loop(loop_pts):
        if len(loop_pts) < 3:
            return None
        poly = BRepBuilderAPI_MakePolygon()
        added = 0
        prev = None
        for pt in loop_pts:
            gp_p = gp_Pnt(float(pt[0]), float(pt[1]), float(pt[2]))
            if prev is None or not gp_p.IsEqual(prev, 1e-6):
                poly.Add(gp_p)
                prev = gp_p
                added += 1
        if added < 3:
            return None
        poly.Close()
        return poly.Wire() if poly.IsDone() else None

    builder = BRep_Builder()
    compound = TopoDS_Compound()
    builder.MakeCompound(compound)
    built_faces = 0
    total_ngons = len(ngon_faces)
    _report("Building B-Rep N-gon faces", f"0 / {total_ngons:,} faces", 58)

    for idx_ng, ng in enumerate(ngon_faces, start=1):
        outer_pts = ng.get("outer") or []
        outer_wire = _make_wire_from_loop(outer_pts)
        if outer_wire is None:
            continue
        nx, ny, nz = ng.get("normal", [0.0, 0.0, 1.0])
        orig = outer_pts[0]
        plane = gp_Pln(gp_Pnt(float(orig[0]), float(orig[1]), float(orig[2])), gp_Dir(float(nx), float(ny), float(nz)))
        face_maker = BRepBuilderAPI_MakeFace(plane, outer_wire, True)
        if not face_maker.IsDone():
            face_maker = BRepBuilderAPI_MakeFace(outer_wire, True)
        if not face_maker.IsDone():
            continue

        for hole_pts in ng.get("inner") or []:
            hole_wire = _make_wire_from_loop(hole_pts)
            if hole_wire is not None:
                try:
                    face_maker.Add(hole_wire)
                except Exception:
                    pass

        if face_maker.IsDone():
            builder.Add(compound, face_maker.Face())
            built_faces += 1
        if total_ngons > 0 and (idx_ng % max(1, total_ngons // 20) == 0 or idx_ng == total_ngons):
            pct = 58 + int(28 * (idx_ng / total_ngons))
            _report("Building B-Rep N-gon faces", f"{idx_ng:,} / {total_ngons:,} faces ({built_faces:,} built)", pct)

    if built_faces == 0:
        _report("Falling back to AP242 tessellated STEP", "No planar B-Rep faces produced", 62)
        return _write_step_ap242_tessellated(vertices, indices, progress_cb=progress_cb)

    def _writer_cb(stage, detail, pct):
        mapped = 86 + int(0.11 * max(0, min(100, pct)))
        _report(stage, detail, mapped)

    return export_shape_to_step_bytes(compound, progress_cb=_writer_cb)


def _unit_frame_from_normal(nx: float, ny: float, nz: float):
    """Returns orthogonal unit basis (u, n) for a plane normal."""
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    if length < 1e-12:
        return (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    nx, ny, nz = nx / length, ny / length, nz / length
    # Choose reference vector least aligned with normal
    if abs(nx) < 0.8:
        rx, ry, rz = 1.0, 0.0, 0.0
    else:
        rx, ry, rz = 0.0, 1.0, 0.0
    ux = ry * nz - rz * ny
    uy = rz * nx - rx * nz
    uz = rx * ny - ry * nx
    ulen = math.sqrt(ux * ux + uy * uy + uz * uz)
    if ulen < 1e-12:
        return (1.0, 0.0, 0.0), (nx, ny, nz)
    return (ux / ulen, uy / ulen, uz / ulen), (nx, ny, nz)


def write_step_ap242_to_file(
    vertices: np.ndarray,
    indices: np.ndarray,
    out_path: str,
    name: str = "GeoParametric3D_Mesh",
    chunk_size: int = 50000,
    progress_cb: Any = None,
    ngon_faces: Optional[List[Dict[str, Any]]] = None,
) -> int:
    """
    Streams a FreeCAD / OpenCASCADE compatible ISO-10303-21 STEP file directly to disk
    using SHELL_BASED_SURFACE_MODEL -> OPEN_SHELL -> FACE_SURFACE (PLANE + POLY_LOOP).
    Unlike bare AP242 TRIANGULATED_FACE_SET (which FreeCAD renders as invisible/empty),
    FACE_SURFACE + POLY_LOOP is natively parsed as visible geometry by FreeCAD and OCCT.
    If ngon_faces are provided, emits N-gon outer/inner loops directly.
    Returns total bytes written.
    """
    def _report(stage: str, detail: str = "", pct: int = 0):
        if callable(progress_cb):
            try:
                progress_cb(stage, detail, int(max(0, min(100, pct))))
            except Exception:
                pass

    safe_name = "".join(c if (c.isalnum() or c in "_-") else "_" for c in name) or "Mesh"

    with open(out_path, "w", encoding="utf-8", buffering=1024 * 1024) as f:
        f.write("ISO-10303-21;\n")
        f.write("HEADER;\n")
        f.write("FILE_DESCRIPTION(('GeoParametric3D STEP Surface/Faceted Export'),'2;1');\n")
        f.write(f"FILE_NAME('{safe_name}.step','',('GeoParametric3D'),(''),'GeoParametric3D','','');\n")
        f.write("FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\n")
        f.write("ENDSEC;\nDATA;\n")

        eid = 1
        def _next_id():
            nonlocal eid
            cur = eid
            eid += 1
            return cur

        id_app_ctx = _next_id()
        f.write(f"#{id_app_ctx}=APPLICATION_CONTEXT('automotive design');\n")
        id_app_proto = _next_id()
        f.write(f"#{id_app_proto}=APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#{id_app_ctx});\n")
        id_prod_ctx = _next_id()
        f.write(f"#{id_prod_ctx}=PRODUCT_CONTEXT('',#{id_app_ctx},'mechanical');\n")
        id_prod = _next_id()
        f.write(f"#{id_prod}=PRODUCT('{safe_name}','{safe_name}','',(#{id_prod_ctx}));\n")
        id_pdf = _next_id()
        f.write(f"#{id_pdf}=PRODUCT_DEFINITION_FORMATION('','',#{id_prod});\n")
        id_pdc = _next_id()
        f.write(f"#{id_pdc}=PRODUCT_DEFINITION_CONTEXT('part definition',#{id_app_ctx},'design');\n")
        id_pd = _next_id()
        f.write(f"#{id_pd}=PRODUCT_DEFINITION('design','',#{id_pdf},#{id_pdc});\n")
        id_pds = _next_id()
        f.write(f"#{id_pds}=PRODUCT_DEFINITION_SHAPE('',#{safe_name!r},#{id_pd});\n")

        id_lu = _next_id()
        f.write(f"#{id_lu}=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\n")
        id_pau = _next_id()
        f.write(f"#{id_pau}=(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.));\n")
        id_sau = _next_id()
        f.write(f"#{id_sau}=(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT());\n")
        id_unc = _next_id()
        f.write(f"#{id_unc}=UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-05),#{id_lu},'distance_accuracy_value','confusion accuracy');\n")
        id_geom_ctx = _next_id()
        f.write(
            f"#{id_geom_ctx}=(GEOMETRIC_REPRESENTATION_CONTEXT(3)"
            f"GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#{id_unc}))"
            f"GLOBAL_UNIT_ASSIGNED_CONTEXT((#{id_lu},#{id_pau},#{id_sau}))"
            f"REPRESENTATION_CONTEXT('Context #1','3D Context with UNIT and UNCERTAINTY'));\n"
        )

        face_ids: List[int] = []
        pt_cache: Dict[Tuple[int, int, int], int] = {}
        dir_cache: Dict[Tuple[int, int, int], int] = {}

        def _fmt(val: float) -> str:
            s = f"{float(val):.4f}".rstrip("0")
            if s.endswith("."):
                s += "0"
            return "0.0" if s == "-0.0" else s

        def _get_pt(x: float, y: float, z: float) -> int:
            key = (int(round(x * 10000.0)), int(round(y * 10000.0)), int(round(z * 10000.0)))
            hit = pt_cache.get(key)
            if hit is not None:
                return hit
            pid = _next_id()
            pt_cache[key] = pid
            f.write(f"#{pid}=CARTESIAN_POINT('',({_fmt(x)},{_fmt(y)},{_fmt(z)}));\n")
            return pid

        def _get_dir(dx: float, dy: float, dz: float) -> int:
            key = (int(round(dx * 100000.0)), int(round(dy * 100000.0)), int(round(dz * 100000.0)))
            hit = dir_cache.get(key)
            if hit is not None:
                return hit
            did = _next_id()
            dir_cache[key] = did
            f.write(f"#{did}=DIRECTION('',({_fmt(dx)},{_fmt(dy)},{_fmt(dz)}));\n")
            return did

        if ngon_faces:
            total = len(ngon_faces)
            _report("Streaming deduplicated N-gon faces", f"0 / {total:,} faces", 60)
            for idx_ng, ng in enumerate(ngon_faces, start=1):
                outer_pts = ng.get("outer") or []
                if len(outer_pts) < 3:
                    continue
                nx, ny, nz = ng.get("normal", [0.0, 0.0, 1.0])
                (ux, uy, uz), (nnx, nny, nnz) = _unit_frame_from_normal(float(nx), float(ny), float(nz))
                orig = outer_pts[0]

                id_orig = _get_pt(float(orig[0]), float(orig[1]), float(orig[2]))
                id_ndir = _get_dir(nnx, nny, nnz)
                id_udir = _get_dir(ux, uy, uz)
                id_ax = _next_id()
                f.write(f"#{id_ax}=AXIS2_PLACEMENT_3D('',#{id_orig},#{id_ndir},#{id_udir});\n")
                id_pln = _next_id()
                f.write(f"#{id_pln}=PLANE('',#{id_ax});\n")

                bound_ids: List[int] = []
                op_ids = [id_orig] + [_get_pt(float(pt[0]), float(pt[1]), float(pt[2])) for pt in outer_pts[1:]]
                id_oloop = _next_id()
                f.write(f"#{id_oloop}=POLY_LOOP('',({','.join(f'#{p}' for p in op_ids)}));\n")
                id_obnd = _next_id()
                f.write(f"#{id_obnd}=FACE_OUTER_BOUND('',#{id_oloop},.T.);\n")
                bound_ids.append(id_obnd)

                for hole in ng.get("inner") or []:
                    if len(hole) < 3:
                        continue
                    hp_ids = [_get_pt(float(pt[0]), float(pt[1]), float(pt[2])) for pt in hole]
                    id_hloop = _next_id()
                    f.write(f"#{id_hloop}=POLY_LOOP('',({','.join(f'#{p}' for p in hp_ids)}));\n")
                    id_hbnd = _next_id()
                    f.write(f"#{id_hbnd}=FACE_BOUND('',#{id_hloop},.F.);\n")
                    bound_ids.append(id_hbnd)

                id_face = _next_id()
                f.write(f"#{id_face}=FACE_SURFACE('',({','.join(f'#{b}' for b in bound_ids)}),#{id_pln},.T.);\n")
                face_ids.append(id_face)

                if idx_ng % max(1, total // 20) == 0 or idx_ng == total:
                    pct = 60 + int(34 * (idx_ng / max(1, total)))
                    _report("Streaming FreeCAD-compatible N-gon faces", f"{idx_ng:,} / {total:,} faces", pct)
        else:
            pos = np.ascontiguousarray(vertices[:, 0:3], dtype=np.float32)
            tris = (
                indices.reshape((-1, 3))
                if len(indices) >= 3
                else np.arange(len(pos) - (len(pos) % 3), dtype=np.uint32).reshape((-1, 3))
            )
            n_pos = len(pos)
            n_tris = len(tris)
            pt_ids: List[int] = []
            for start in range(0, n_pos, chunk_size):
                end = min(n_pos, start + chunk_size)
                lines = []
                for x, y, z in pos[start:end].tolist():
                    pid = _next_id()
                    pt_ids.append(pid)
                    lines.append(f"#{pid}=CARTESIAN_POINT('',({x:.6g},{y:.6g},{z:.6g}));\n")
                f.write("".join(lines))
                pct = 60 + int(15 * (end / max(1, n_pos)))
                _report("Streaming STEP vertices", f"{end:,} / {n_pos:,} vertices", pct)

            for t_idx in range(n_tris):
                a, b, c = int(tris[t_idx, 0]), int(tris[t_idx, 1]), int(tris[t_idx, 2])
                if a == b or b == c or c == a:
                    continue
                v0, v1, v2 = pos[a], pos[b], pos[c]
                e1 = v1 - v0
                e2 = v2 - v0
                cx = float(e1[1] * e2[2] - e1[2] * e2[1])
                cy = float(e1[2] * e2[0] - e1[0] * e2[2])
                cz = float(e1[0] * e2[1] - e1[1] * e2[0])
                (ux, uy, uz), (nnx, nny, nnz) = _unit_frame_from_normal(cx, cy, cz)
                id_ndir = _next_id()
                id_udir = _next_id()
                id_ax = _next_id()
                id_pln = _next_id()
                id_loop = _next_id()
                id_bnd = _next_id()
                id_face = _next_id()
                f.write(
                    f"#{id_ndir}=DIRECTION('',({nnx:.6g},{nny:.6g},{nnz:.6g}));\n"
                    f"#{id_udir}=DIRECTION('',({ux:.6g},{uy:.6g},{uz:.6g}));\n"
                    f"#{id_ax}=AXIS2_PLACEMENT_3D('',#{pt_ids[a]},#{id_ndir},#{id_udir});\n"
                    f"#{id_pln}=PLANE('',#{id_ax});\n"
                    f"#{id_loop}=POLY_LOOP('',(#{pt_ids[a]},#{pt_ids[b]},#{pt_ids[c]}));\n"
                    f"#{id_bnd}=FACE_OUTER_BOUND('',#{id_loop},.T.);\n"
                    f"#{id_face}=FACE_SURFACE('',(#{id_bnd}),#{id_pln},.T.);\n"
                )
                face_ids.append(id_face)
                if (t_idx + 1) % max(1, n_tris // 20) == 0 or (t_idx + 1) == n_tris:
                    pct = 75 + int(20 * ((t_idx + 1) / max(1, n_tris)))
                    _report("Streaming FreeCAD-compatible faces", f"{t_idx + 1:,} / {n_tris:,} faces", pct)

        id_shell = _next_id()
        f.write(f"#{id_shell}=OPEN_SHELL('',({','.join(f'#{fid}' for fid in face_ids)}));\n")
        id_sbsm = _next_id()
        f.write(f"#{id_sbsm}=SHELL_BASED_SURFACE_MODEL('',(#{id_shell}));\n")
        id_rep = _next_id()
        f.write(f"#{id_rep}=MANIFOLD_SURFACE_SHAPE_REPRESENTATION('',(#{id_sbsm}),#{id_geom_ctx});\n")
        id_sdr = _next_id()
        f.write(f"#{id_sdr}=SHAPE_DEFINITION_REPRESENTATION(#{id_pds},#{id_rep});\n")
        f.write("ENDSEC;\nEND-ISO-10303-21;\n")

    size_bytes = os.path.getsize(out_path)
    _report("STEP file ready on disk", f"{size_bytes/1048576:.2f} MB ({len(face_ids):,} visible faces)", 96)
    return size_bytes


def build_step_from_mesh_to_file(
    vertices: np.ndarray,
    indices: np.ndarray,
    out_path: str,
    name: str = "GeoParametric3D_Mesh",
    max_tris: int = 2500000,
    brep_face_cap: int = 150000,
    progress_cb: Any = None,
) -> int:
    """
    Converts a triangulated mesh to a STEP file on disk, keeping memory flat for large exports.
    Uses N-gon coplanar face dissolution + OpenCASCADE B-Rep first; streams chunked AP242
    directly to disk when non-coplanar face count exceeds brep_face_cap.
    Returns total bytes written.
    """
    from src.core.sdf import dissolve_coplanar_triangles

    def _report(stage: str, detail: str = "", pct: int = 0):
        if callable(progress_cb):
            try:
                progress_cb(stage, detail, int(max(0, min(100, pct))))
            except Exception:
                pass

    tris = indices.reshape((-1, 3)) if len(indices) >= 3 else np.arange(len(vertices) - (len(vertices) % 3), dtype=np.uint32).reshape((-1, 3))
    num_tris = len(tris)
    if num_tris > max_tris:
        raise ValueError(
            f"Mesh has {num_tris:,} triangles, exceeding the {max_tris:,} triangle STEP export limit. Decimate first or export as STL/OBJ/XBF."
        )

    from src.core.primitive_fitter import detect_analytical_primitives

    _report("Analyzing mesh for STEP export", f"{len(vertices):,} vertices, {num_tris:,} triangles", 5)

    def _prim_cb(stage, detail, pct):
        _report(stage, detail, 6 + int(0.20 * max(0, min(100, pct))))

    fitted_primitives, remaining_tris = detect_analytical_primitives(vertices, tris, progress_cb=_prim_cb)

    def _dissolve_cb(stage, detail, pct):
        mapped = 28 + int(0.27 * max(0, min(100, pct)))
        _report(stage, detail, mapped)

    ngon_faces = dissolve_coplanar_triangles(vertices, remaining_tris, progress_cb=_dissolve_cb) if len(remaining_tris) > 0 else []
    if not ngon_faces or len(ngon_faces) > brep_face_cap:
        if num_tris > brep_face_cap:
            _report("Switching to chunked AP242 STEP", f"{len(ngon_faces):,} faces exceed {brep_face_cap:,} B-Rep cap", 58)
            return write_step_ap242_to_file(vertices, indices, out_path, name=name, progress_cb=progress_cb, ngon_faces=ngon_faces or None)

    backend, occ = _load_occt_bindings()
    if backend == "OCC.Core":
        from OCC.Core.gp import gp_Pnt, gp_Dir, gp_Pln
        from OCC.Core.BRep import BRep_Builder
        from OCC.Core.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
        from OCC.Core.TopoDS import TopoDS_Compound
    else:
        from OCP.gp import gp_Pnt, gp_Dir, gp_Pln
        from OCP.BRep import BRep_Builder
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
        from OCP.TopoDS import TopoDS_Compound

    def _make_wire_from_loop(loop_pts):
        if len(loop_pts) < 3:
            return None
        poly = BRepBuilderAPI_MakePolygon()
        added = 0
        prev = None
        for pt in loop_pts:
            gp_p = gp_Pnt(float(pt[0]), float(pt[1]), float(pt[2]))
            if prev is None or not gp_p.IsEqual(prev, 1e-6):
                poly.Add(gp_p)
                prev = gp_p
                added += 1
        if added < 3:
            return None
        poly.Close()
        return poly.Wire() if poly.IsDone() else None

    builder = BRep_Builder()
    compound = TopoDS_Compound()
    builder.MakeCompound(compound)
    built_faces = 0
    total_ngons = len(ngon_faces)
    _report("Building B-Rep N-gon faces", f"0 / {total_ngons:,} faces", 58)

    for idx_ng, ng in enumerate(ngon_faces, start=1):
        outer_pts = ng.get("outer") or []
        outer_wire = _make_wire_from_loop(outer_pts)
        if outer_wire is None:
            continue
        nx, ny, nz = ng.get("normal", [0.0, 0.0, 1.0])
        orig = outer_pts[0]
        plane = gp_Pln(gp_Pnt(float(orig[0]), float(orig[1]), float(orig[2])), gp_Dir(float(nx), float(ny), float(nz)))
        face_maker = BRepBuilderAPI_MakeFace(plane, outer_wire, True)
        if not face_maker.IsDone():
            face_maker = BRepBuilderAPI_MakeFace(outer_wire, True)
        if not face_maker.IsDone():
            continue

        for hole_pts in ng.get("inner") or []:
            hole_wire = _make_wire_from_loop(hole_pts)
            if hole_wire is not None:
                try:
                    face_maker.Add(hole_wire)
                except Exception:
                    pass

        if face_maker.IsDone():
            builder.Add(compound, face_maker.Face())
            built_faces += 1
        if total_ngons > 0 and (idx_ng % max(1, total_ngons // 20) == 0 or idx_ng == total_ngons):
            pct = 58 + int(28 * (idx_ng / total_ngons))
            _report("Building B-Rep N-gon faces", f"{idx_ng:,} / {total_ngons:,} faces ({built_faces:,} built)", pct)

    if built_faces == 0 and not fitted_primitives:
        _report("Falling back to chunked AP242 STEP", "No planar B-Rep faces produced", 62)
        return write_step_ap242_to_file(vertices, indices, out_path, name=name, progress_cb=progress_cb)

    def _writer_cb(stage, detail, pct):
        mapped = 86 + int(0.11 * max(0, min(100, pct)))
        _report(stage, detail, mapped)

    # Add smooth, line-free analytical primitive surfaces (Cylinders, Cones, Spheres)
    if fitted_primitives:
        try:
            if backend == "OCC.Core":
                from OCC.Core.gp import gp_Ax2, gp_Ax3, gp_Cylinder, gp_Cone, gp_Sphere
            else:
                from OCP.gp import gp_Ax2, gp_Ax3, gp_Cylinder, gp_Cone, gp_Sphere
            prim_built = 0
            for pr in fitted_primitives:
                ptype = pr.get("type")
                try:
                    if ptype == "cylinder":
                        ox, oy, oz = pr["origin"]
                        ax, ay, az = pr["axis"]
                        ux, uy, uz = pr["x_dir"]
                        ax3 = gp_Ax3(gp_Pnt(ox, oy, oz), gp_Dir(ax, ay, az), gp_Dir(ux, uy, uz))
                        cyl = gp_Cylinder(ax3, float(pr["radius"]))
                        fm = BRepBuilderAPI_MakeFace(cyl, float(pr["u_min"]), float(pr["u_max"]), 0.0, float(pr["height"]))
                        if fm.IsDone():
                            builder.Add(compound, fm.Face())
                            prim_built += 1
                    elif ptype == "cone":
                        ox, oy, oz = pr["origin"]
                        ax, ay, az = pr["axis"]
                        ux, uy, uz = pr["x_dir"]
                        ax3 = gp_Ax3(gp_Pnt(ox, oy, oz), gp_Dir(ax, ay, az), gp_Dir(ux, uy, uz))
                        cone = gp_Cone(ax3, float(pr["half_angle"]), float(pr["ref_radius"]))
                        fm = BRepBuilderAPI_MakeFace(cone, float(pr["u_min"]), float(pr["u_max"]), 0.0, float(pr["slant_height"]))
                        if fm.IsDone():
                            builder.Add(compound, fm.Face())
                            prim_built += 1
                    elif ptype == "sphere":
                        cx, cy, cz = pr["center"]
                        ax3 = gp_Ax3(gp_Pnt(cx, cy, cz), gp_Dir(0.0, 0.0, 1.0), gp_Dir(1.0, 0.0, 0.0))
                        sph = gp_Sphere(ax3, float(pr["radius"]))
                        fm = BRepBuilderAPI_MakeFace(sph)
                        if fm.IsDone():
                            builder.Add(compound, fm.Face())
                            prim_built += 1
                except Exception:
                    continue
            _report("Built analytical surfaces", f"{prim_built:,} / {len(fitted_primitives):,} smooth cylinders/cones/spheres", 86)
        except Exception:
            pass

    # Merge adjacent coplanar / same-domain faces and drop seam lines with OCCT kernel
    export_shape = compound
    try:
        if backend == "OCC.Core":
            from OCC.Core.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
        else:
            from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
        _report("Unifying same-domain faces", "Merging coplanar seams with OpenCASCADE", 87)
        unifier = ShapeUpgrade_UnifySameDomain(compound, True, True, False)
        unifier.Build()
        unified = unifier.Shape()
        if unified is not None and not unified.IsNull():
            export_shape = unified
    except Exception:
        pass

    _report("Transferring B-Rep to STEP", "Writing directly to disk", 89)
    writer = occ["STEPControl_Writer"]()
    writer.Transfer(export_shape, occ["STEPControl_AsIs"])
    status = writer.Write(out_path)
    if status != occ["IFSelect_RetDone"]:
        raise RuntimeError(f"STEPControl_Writer failed with status {status}")
    size_bytes = os.path.getsize(out_path)
    _report("STEP file ready on disk", f"{size_bytes/1048576:.2f} MB", 96)
    return size_bytes

class OCCTImporter(BaseImporter):
    """
    Dual-Route CAD Ingestion Engine for STEP and IGES files.
    Supports both cadquery-ocp (OCP 7.x/8.x) and pythonocc-core (OCC.Core).
    """

    def supported_extensions(self) -> List[str]:
        return [".step", ".stp", ".iges", ".igs"]

    def compute_adaptive_deflection(self, bbox_diagonal: float) -> Tuple[float, float]:
        """
        Calculates linear and angular deflection based on CAD bounding box diagonal:
        delta_linear = max(0.1, D_bbox / 200.0), delta_angular = 0.50 rad.
        """
        linear_deflection = max(0.05, float(bbox_diagonal) / 200.0) if bbox_diagonal > 0 else 0.1
        angular_deflection = 0.50  # ~28.6 degrees
        return linear_deflection, angular_deflection

    def import_bytes(self, data: bytes, filename: str = "", **kwargs) -> ImportResult:
        """Ingests STEP/IGES binary or ASCII byte stream using OpenCASCADE (OCP or OCC.Core)."""
        ext = os.path.splitext(filename)[1].lower() if filename else ".step"
        try:
            return self._import_occt_native(data, ext, filename, **kwargs)
        except ImportError as ex:
            raise RuntimeError(
                "STEP/IGES import requires OpenCASCADE Python bindings (cadquery-ocp or pythonocc-core). "
                f"Details: {ex}"
            ) from ex
        except Exception as ex:
            raise ValueError(
                f"Failed to parse {ext.upper()} file '{filename}' with OpenCASCADE: {ex}"
            ) from ex

    def _import_occt_native(self, data: bytes, ext: str, filename: str, **kwargs) -> ImportResult:
        """Primary OpenCASCADE dual-route geometry extraction (works with OCP 8.x and OCC.Core)."""
        progress_cb = kwargs.get("progress_cb")
        def _report(stage: str, detail: str = "", pct: int = 0):
            if callable(progress_cb):
                try:
                    progress_cb(stage, detail, int(max(0, min(100, pct))))
                except Exception:
                    pass

        _report("Loading OpenCASCADE kernel", "Initializing OCP / OCC.Core", 5)
        backend_name, occ = _load_occt_bindings()

        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(data)
            tmp_path = tmp.name

        try:
            if ext in [".iges", ".igs"]:
                _report("Reading IGES file", f"Parsing {os.path.basename(filename)} ({len(data)/1048576:.1f} MB)", 12)
                reader = occ["IGESControl_Reader"]()
                status = reader.ReadFile(tmp_path)
                if status != occ["IFSelect_RetDone"]:
                    raise ValueError(f"IGES reader failed with status {status}")
                reader.TransferRoots()
                shape = reader.OneShape()
            else:
                _report("Reading STEP file", f"Parsing {os.path.basename(filename)} ({len(data)/1048576:.1f} MB)", 12)
                reader = occ["STEPControl_Reader"]()
                status = reader.ReadFile(tmp_path)
                if status != occ["IFSelect_RetDone"]:
                    raise ValueError(f"STEP reader failed with status {status}")
                reader.TransferRoots()
                shape = reader.OneShape()
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

        if shape is None or shape.IsNull():
            raise ValueError("Loaded OpenCASCADE shape is null")

        _report("Computing bounds & mass properties", "Calculating bounding box and adaptive deflection", 24)
        # Compute bounding box & diagonal (OCP 8.x safe)
        bbox = occ["Bnd_Box"]()
        occ["bnd_add"](shape, bbox)
        xmin, ymin, zmin, xmax, ymax, zmax = _get_bbox_limits(bbox)
        diag = math.sqrt((xmax - xmin) ** 2 + (ymax - ymin) ** 2 + (zmax - zmin) ** 2)
        quality = str(kwargs.get("mesh_quality") or "standard").strip().lower()
        if quality in {"threaded", "feature", "high_detail"}:
            # Fine display tessellation for helical threads, knurls and small
            # edge breaks.  This changes only the viewport mesh; `shape` is
            # retained as the native TopoDS_Shape for exact STEP export.
            lin_def = max(0.0025, min(0.02, diag / 2000.0 if diag > 0 else 0.01))
            ang_def = 0.12
        elif quality in {"fine", "high"}:
            lin_def = max(0.01, min(0.05, diag / 1000.0 if diag > 0 else 0.02))
            ang_def = 0.20
        else:
            lin_def, ang_def = self.compute_adaptive_deflection(diag)

        # Volumetric and surface area computation
        volume_cm3 = 0.0
        surface_area_cm2 = 0.0
        try:
            vprops = occ["GProp_GProps"]()
            occ["volume_props"](shape, vprops)
            volume_cm3 = max(0.0, float(vprops.Mass()) / 1000.0)
        except Exception:
            volume_cm3 = 0.0
        try:
            sprops = occ["GProp_GProps"]()
            occ["surface_props"](shape, sprops)
            surface_area_cm2 = max(0.0, float(sprops.Mass()) / 100.0)
        except Exception:
            surface_area_cm2 = 0.0

        _report("Tessellating B-Rep faces", f"Running parallel incremental mesh (deflection {lin_def:.3f} mm)", 35)
        # Execute dynamic adaptive meshing on the shape
        mesh = occ["BRepMesh_IncrementalMesh"](shape, lin_def, False, ang_def, True)
        mesh.Perform()

        all_verts: List[List[float]] = []
        all_indices: List[int] = []
        planar_loops: List[PlanarLoop] = []
        face_groups: List[Dict[str, Any]] = []
        vert_offset = 0
        face_idx = 0

        # Count faces first so progress % is accurate
        total_faces = 0
        cnt_exp = occ["TopExp_Explorer"](shape, occ["TopAbs_FACE"])
        while cnt_exp.More():
            total_faces += 1
            cnt_exp.Next()
        _report("Extracting face meshes", f"0 / {total_faces:,} faces", 50)

        face_exp = occ["TopExp_Explorer"](shape, occ["TopAbs_FACE"])
        while face_exp.More():
            face = occ["as_face"](face_exp.Current())
            adaptor = occ["BRepAdaptor_Surface"](face)
            is_plane = (adaptor.GetType() == occ["GeomAbs_Plane"])
            face_outer_wire: List[List[float]] = []

            if is_plane:
                try:
                    gp_pln = adaptor.Plane()
                    pln_pos = gp_pln.Location()
                    pln_dir = gp_pln.Axis().Direction()
                    plane_norm = (pln_dir.X(), pln_dir.Y(), pln_dir.Z())
                    plane_orig = (pln_pos.X(), pln_pos.Y(), pln_pos.Z())

                    wire_exp = occ["TopExp_Explorer"](face, occ["TopAbs_WIRE"])
                    is_outer = True
                    while wire_exp.More():
                        wire = occ["as_wire"](wire_exp.Current())
                        w_explorer = occ["BRepTools_WireExplorer"](wire)
                        loop_pts: List[List[float]] = []
                        while w_explorer.More():
                            v = w_explorer.CurrentVertex()
                            p = occ["pnt"](v)
                            loop_pts.append([p.X(), p.Y(), p.Z()])
                            w_explorer.Next()
                        if len(loop_pts) >= 3:
                            planar_loops.append(PlanarLoop(
                                points=np.array(loop_pts, dtype=np.float32),
                                is_outer=is_outer,
                                plane_normal=plane_norm,
                                plane_origin=plane_orig,
                            ))
                            if is_outer:
                                face_outer_wire = list(loop_pts)
                        is_outer = False
                        wire_exp.Next()
                except Exception:
                    pass

            loc = occ["TopLoc_Location"]()
            triangulation = occ["triangulation"](face, loc)
            if triangulation is not None:
                has_trsf = not loc.IsIdentity()
                trsf = loc.Transformation() if has_trsf else None
                num_nodes = triangulation.NbNodes()
                num_triangles = triangulation.NbTriangles()

                for i in range(1, num_nodes + 1):
                    pnt = triangulation.Node(i)
                    if trsf is not None:
                        pnt = pnt.Transformed(trsf)
                    all_verts.append([
                        float(pnt.X()), float(pnt.Y()), float(pnt.Z()),
                        0.0, 0.0, 1.0,
                        0.0, 0.0,
                    ])

                is_reversed = (face.Orientation() == occ["TopAbs_REVERSED"])
                face_tri_indices: List[int] = []
                for i in range(1, num_triangles + 1):
                    tri = triangulation.Triangle(i)
                    i1, i2, i3 = tri.Get()
                    if is_reversed:
                        i2, i3 = i3, i2
                    tri_start = len(all_indices) // 3
                    all_indices.extend([
                        vert_offset + (i1 - 1),
                        vert_offset + (i2 - 1),
                        vert_offset + (i3 - 1),
                    ])
                    face_tri_indices.append(tri_start)

                face_groups.append({
                    "face_id": face_idx,
                    "is_planar": is_plane,
                    "triangle_indices": face_tri_indices,
                    "outer_wire_vertices": face_outer_wire,
                })
                vert_offset += num_nodes

            face_idx += 1
            if total_faces > 0 and (face_idx % max(1, total_faces // 20) == 0 or face_idx == total_faces):
                pct = 50 + int(32 * (face_idx / total_faces))
                _report("Extracting face meshes", f"{face_idx:,} / {total_faces:,} faces ({len(all_verts):,} verts)", pct)
            face_exp.Next()

        if all_verts and all_indices:
            verts_np = np.array(all_verts, dtype=np.float32)
            indices_np = np.array(all_indices, dtype=np.uint32)
            _report("Calculating vertex normals", f"{len(verts_np):,} vertices, {len(indices_np)//3:,} triangles", 88)
            self._recalculate_normals(verts_np, indices_np)
        else:
            verts_np = np.zeros((0, 8), dtype=np.float32)
            indices_np = np.zeros(0, dtype=np.uint32)

        _report("Packing VBO buffer", f"{len(verts_np):,} vertices (32-byte stride)", 95)
        b_min, b_max, extents, center = self.compute_bounds(verts_np)

        mask = AttributeMask.build_mask(AttributeMask.POSITION | AttributeMask.NORMAL | AttributeMask.UV)
        header = XBFHeader(
            format_type=FormatType.BREP_SOLID,
            vertex_count=len(verts_np),
            index_count=len(indices_np),
            interleaved_stride=32,
            command_id=CommandID.FULL_SYNC,
            attribute_mask=mask,
        )

        return ImportResult(
            header=header,
            vertices=verts_np,
            indices=indices_np,
            bbox_min=b_min,
            bbox_max=b_max,
            center=center,
            extents=extents,
            volume_cm3=volume_cm3,
            surface_area_cm2=surface_area_cm2,
            planar_loops=planar_loops,
            face_groups=face_groups,
            metadata={"importer": backend_name, "source": filename, "deflection_mm": lin_def, "angular_deflection_rad": ang_def, "mesh_quality": quality, "native_brep_retained": True, "occ_shape": shape},
        )

    @staticmethod
    def _recalculate_normals(vertices: np.ndarray, indices: np.ndarray) -> None:
        """Accumulates face normals into per-vertex normal vectors."""
        if len(vertices) == 0 or len(indices) == 0:
            return
        normals = np.zeros((len(vertices), 3), dtype=np.float32)
        tris = indices.reshape((-1, 3))
        pos = vertices[:, 0:3]

        v0 = pos[tris[:, 0]]
        v1 = pos[tris[:, 1]]
        v2 = pos[tris[:, 2]]
        face_normals = np.cross(v1 - v0, v2 - v0)

        for i in range(3):
            np.add.at(normals, tris[:, i], face_normals)

        norms = np.linalg.norm(normals, axis=1, keepdims=True)
        norms[norms == 0.0] = 1.0
        normals = normals / norms
        vertices[:, 3:6] = normals
