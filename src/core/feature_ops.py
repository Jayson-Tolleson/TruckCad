"""Authoritative OpenCASCADE feature operations for GeoParametric3D.

All returned shapes are B-Rep.  A feature failure raises FeatureOperationError;
callers must never record a feature as successful unless a valid result exists.
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence

import numpy as np


class FeatureOperationError(RuntimeError):
    """A requested CAD feature could not be constructed reliably."""


def _shape_is_usable(shape) -> bool:
    from OCP.BRepCheck import BRepCheck_Analyzer
    return shape is not None and not shape.IsNull() and BRepCheck_Analyzer(shape).IsValid()


def _shape_volume(shape) -> float:
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return float(props.Mass())


def _finite_point(point, label: str) -> np.ndarray:
    try:
        value = np.asarray(point, dtype=float)
    except (TypeError, ValueError) as exc:
        raise FeatureOperationError(f"{label} must be a 3D coordinate.") from exc
    if value.shape != (3,) or not np.all(np.isfinite(value)):
        raise FeatureOperationError(f"{label} must contain three finite coordinates.")
    return value


def shape_from_part(part, cached_shape=None):
    """Get an OCC shape in document/world coordinates for supported parametric parts.

    This deliberately refuses unknown display-mesh primitives instead of silently
    substituting a box, which would modify geometry the user did not select.
    """
    if cached_shape is not None:
        return cached_shape

    from OCP.BRepPrimAPI import (
        BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder,
        BRepPrimAPI_MakeSphere, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeTorus,
        BRepPrimAPI_MakePrism,
    )
    from OCP.BRepBuilderAPI import (
        BRepBuilderAPI_Transform, BRepBuilderAPI_GTransform,
        BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace,
        BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire,
        BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid,
    )
    from OCP.TopoDS import TopoDS
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt, gp_Vec, gp_Trsf, gp_Ax1, gp_Dir, gp_Ax2, gp_Elips, gp_GTrsf

    if part.mesh_vertices is not None and str(part.mesh_type).lower() in ("imported_mesh", "mesh", "stl", "obj", "ply"):
        raise FeatureOperationError(
            "This imported mesh has no retained B-Rep topology. Import a STEP/IGES B-Rep or convert the mesh to a solid before applying this feature."
        )

    sx, sy, sz = [max(0.001, float(v)) for v in (list(part.scale) + [1.0, 1.0, 1.0])[:3]]
    w, h, d = [max(0.1, float(x)) for x in part.dimensions_mm]
    mesh_type = str(part.mesh_type or "box").lower()

    if mesh_type == "cylinder":
        radius = max(0.1, float(part.params.get("radius_mm", max(w, d) * 0.5)))
        height = max(0.1, float(part.params.get("height_mm", h)))
        axis = gp_Ax2(gp_Pnt(0.0, -height * 0.5, 0.0), gp_Dir(0, 1, 0), gp_Dir(1, 0, 0))
        shape = BRepPrimAPI_MakeCylinder(axis, radius, height).Shape()
    elif mesh_type == "sphere":
        radius = max(0.1, float(part.params.get("radius_mm", max(w, h, d) * 0.5)))
        shape = BRepPrimAPI_MakeSphere(gp_Pnt(0, 0, 0), radius).Shape()
    elif mesh_type == "cone":
        rb = max(0.1, float(part.params.get("bottom_radius_mm", max(w, d) * 0.5)))
        rt = max(0.0, float(part.params.get("top_radius_mm", 0.0)))
        height = max(0.1, float(part.params.get("height_mm", h)))
        axis = gp_Ax2(gp_Pnt(0.0, -height * 0.5, 0.0), gp_Dir(0, 1, 0), gp_Dir(1, 0, 0))
        shape = BRepPrimAPI_MakeCone(axis, rb, rt, height).Shape()
    elif mesh_type == "torus":
        major = max(0.1, float(part.params.get("major_radius_mm", 120.0)))
        minor = max(0.1, float(part.params.get("minor_radius_mm", 30.0)))
        axis = gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0), gp_Dir(1, 0, 0))
        shape = BRepPrimAPI_MakeTorus(axis, major, minor).Shape()
    elif mesh_type == "prism":
        sides = max(3, min(128, int(part.params.get("sides", 6))))
        radius = max(0.1, float(part.params.get("radius_mm", max(w, d) * 0.5)))
        height = max(0.1, float(part.params.get("height_mm", h)))
        polygon = BRepBuilderAPI_MakePolygon()
        for i in range(sides):
            angle = 2.0 * math.pi * i / sides
            polygon.Add(gp_Pnt(radius * math.cos(angle), -height * 0.5, radius * math.sin(angle)))
        polygon.Close()
        if not polygon.IsDone():
            raise FeatureOperationError("Could not reconstruct the selected polygon prism.")
        profile = BRepBuilderAPI_MakeFace(polygon.Wire())
        if not profile.IsDone():
            raise FeatureOperationError("The selected polygon prism has an invalid profile.")
        shape = BRepPrimAPI_MakePrism(profile.Face(), gp_Vec(0, height, 0), True).Shape()
    elif mesh_type == "ellipse":
        major = max(0.1, float(part.params.get("semi_major_mm", w / 2.0)))
        minor = max(0.1, float(part.params.get("semi_minor_mm", d / 3.0)))
        height = max(0.1, float(part.params.get("height_mm", h * 0.4)) * sy)
        axis = gp_Ax2(gp_Pnt(0, -height * 0.5, 0), gp_Dir(0, 1, 0), gp_Dir(1, 0, 0))
        edge = BRepBuilderAPI_MakeEdge(gp_Elips(axis, major, minor)).Edge()
        wire = BRepBuilderAPI_MakeWire(edge).Wire()
        face = BRepBuilderAPI_MakeFace(wire)
        if not face.IsDone():
            raise FeatureOperationError("Could not reconstruct the selected elliptical profile.")
        shape = BRepPrimAPI_MakePrism(face.Face(), gp_Vec(0, height, 0), True).Shape()
    elif mesh_type == "tube":
        outer = max(1.0, float(part.params.get("outer_radius_mm", max(w, d) * 0.5)))
        wall = max(0.1, float(part.params.get("wall_thickness_mm", max(2.0, outer * 0.15))))
        inner = max(0.5, min(outer - 0.1, outer - wall))
        length = max(0.1, float(part.params.get("length_mm", h)))
        axis_outer = gp_Ax2(gp_Pnt(0, -length * 0.5, 0), gp_Dir(0, 1, 0), gp_Dir(1, 0, 0))
        axis_inner = gp_Ax2(gp_Pnt(0, -length * 0.5 - 1.0, 0), gp_Dir(0, 1, 0), gp_Dir(1, 0, 0))
        outer_shape = BRepPrimAPI_MakeCylinder(axis_outer, outer, length).Shape()
        inner_shape = BRepPrimAPI_MakeCylinder(axis_inner, inner, length + 2.0).Shape()
        cut = BRepAlgoAPI_Cut(outer_shape, inner_shape); cut.Build()
        if not cut.IsDone():
            raise FeatureOperationError("Could not reconstruct the selected tube primitive.")
        shape = cut.Shape()
    elif mesh_type == "ellipsoid":
        rx = max(0.1, float(part.params.get("rx_mm", w / 2.0)))
        ry = max(0.1, float(part.params.get("ry_mm", h / 2.0)))
        rz = max(0.1, float(part.params.get("rz_mm", d / 2.0)))
        unit_sphere = BRepPrimAPI_MakeSphere(gp_Pnt(0, 0, 0), 1.0).Shape()
        scale = gp_GTrsf()
        scale.SetValue(1, 1, rx); scale.SetValue(1, 2, 0); scale.SetValue(1, 3, 0)
        scale.SetValue(2, 1, 0); scale.SetValue(2, 2, ry); scale.SetValue(2, 3, 0)
        scale.SetValue(3, 1, 0); scale.SetValue(3, 2, 0); scale.SetValue(3, 3, rz)
        shape = BRepBuilderAPI_GTransform(unit_sphere, scale, True).Shape()
    elif mesh_type in ("wedge", "pyramid"):
        sewing = BRepBuilderAPI_Sewing(1e-6)
        if mesh_type == "wedge":
            x = max(0.1, float(part.params.get("dx_mm", w))) * 0.5
            y = max(0.1, float(part.params.get("dy_mm", h))) * 0.5
            z = max(0.1, float(part.params.get("dz_mm", d))) * 0.5
            a, b, c, d0 = (-x, -y, -z), (x, -y, -z), (x, -y, z), (-x, -y, z)
            e, f = (x, y, -z), (-x, y, -z)
            face_points = [[a, b, c, d0], [a, b, e, f], [d0, c, e, f], [a, d0, f], [b, e, c]]
        else:
            base = max(0.1, float(part.params.get("base_size_mm", max(w, d)))) * 0.5
            height = max(0.1, float(part.params.get("height_mm", h)))
            y0, y1 = -height * 0.5, height * 0.5
            corners = [(-base, y0, base), (base, y0, base), (base, y0, -base), (-base, y0, -base)]
            apex = (0.0, y1, 0.0)
            face_points = [corners] + [[corners[i], corners[(i + 1) % 4], apex] for i in range(4)]
        for points in face_points:
            polygon = BRepBuilderAPI_MakePolygon()
            for point in points:
                polygon.Add(gp_Pnt(*point))
            polygon.Close()
            face = BRepBuilderAPI_MakeFace(polygon.Wire())
            if not face.IsDone():
                raise FeatureOperationError(f"Could not reconstruct a planar face of the selected {mesh_type}.")
            sewing.Add(face.Face())
        sewing.Perform()
        sewn = sewing.SewedShape()
        try:
            shell = TopoDS.Shell_s(sewn)
        except Exception as exc:
            raise FeatureOperationError(f"Could not sew the selected {mesh_type} into a closed shell.") from exc
        solid = BRepBuilderAPI_MakeSolid(shell).Solid()
        from OCP.GProp import GProp_GProps
        from OCP.BRepGProp import BRepGProp
        volume_props = GProp_GProps(); BRepGProp.VolumeProperties_s(solid, volume_props)
        if volume_props.Mass() < 0:
            solid.Reverse()
        shape = solid
    elif mesh_type in ("box", "cube", "rectangular_prism", ""):
        shape = BRepPrimAPI_MakeBox(gp_Pnt(-w * 0.5, -h * 0.5, -d * 0.5), w, h, d).Shape()
    else:
        raise FeatureOperationError(
            f"The selected '{mesh_type}' display primitive has no verified B-Rep reconstruction yet. No geometry was changed."
        )

    if any(abs(value - 1.0) > 1e-9 for value in (sx, sy, sz)):
        scale_transform = gp_GTrsf()
        scale_transform.SetValue(1, 1, sx); scale_transform.SetValue(1, 2, 0); scale_transform.SetValue(1, 3, 0)
        scale_transform.SetValue(2, 1, 0); scale_transform.SetValue(2, 2, sy); scale_transform.SetValue(2, 3, 0)
        scale_transform.SetValue(3, 1, 0); scale_transform.SetValue(3, 2, 0); scale_transform.SetValue(3, 3, sz)
        shape = BRepBuilderAPI_GTransform(shape, scale_transform, True).Shape()

    for angle, axis in zip(part.rotation_deg, (gp_Dir(1, 0, 0), gp_Dir(0, 1, 0), gp_Dir(0, 0, 1))):
        if abs(float(angle)) > 1e-8:
            tr = gp_Trsf(); tr.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), axis), math.radians(float(angle)))
            shape = BRepBuilderAPI_Transform(shape, tr, True).Shape()
    tr = gp_Trsf(); tr.SetTranslation(gp_Vec(*[float(x) for x in part.position_mm]))
    shape = BRepBuilderAPI_Transform(shape, tr, True).Shape()
    if not _shape_is_usable(shape):
        raise FeatureOperationError("Could not reconstruct a valid B-Rep from the selected part.")
    return shape


def _distance_vertex_to_shape(point: Sequence[float], target):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.gp import gp_Pnt
    vertex = BRepBuilderAPI_MakeVertex(gp_Pnt(float(point[0]), float(point[1]), float(point[2]))).Vertex()
    dist = BRepExtrema_DistShapeShape(vertex, target)
    dist.Perform()
    return dist.Value() if dist.IsDone() else math.inf


def _edge_is_surface_seam(edge, edge_faces) -> bool:
    """Return True when an edge is only a periodic-surface seam.

    A cylinder's U-periodic seam is represented as a TopoDS_Edge, and can be
    exposed by triangle-mesh boundary picking, but it is not a physical model
    edge. BRepFilletAPI and BRepChamfer cannot build a blend on that seam.
    """
    if edge_faces is None or edge_faces.IsEmpty():
        return False
    from OCP.BRep import BRep_Tool
    from OCP.TopoDS import TopoDS

    # MapShapesAndAncestors records a seam edge twice against its periodic face.
    # The first ancestor is sufficient: IsClosed(edge, face) specifically tests
    # whether the edge has two p-curves on that face.
    try:
        face = TopoDS.Face_s(edge_faces.First())
        return bool(BRep_Tool.IsClosed_s(edge, face))
    except Exception:
        # Do not classify an edge as a seam when the installed binding cannot
        # answer; the feature builder will still validate the resulting B-Rep.
        return False


def _find_seam_edges_via_faces(shape):
    """Fallback seam-edge detection when TopTools_IndexedDataMapOfShapeListOfShape is absent."""
    from OCP.BRep import BRep_Tool
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    cast_face = TopoDS.Face_s if hasattr(TopoDS, "Face_s") else TopoDS.Face
    cast_edge = TopoDS.Edge_s if hasattr(TopoDS, "Edge_s") else TopoDS.Edge
    seam_edges = []
    face_exp = TopExp_Explorer(shape, TopAbs_FACE)
    while face_exp.More():
        face = cast_face(face_exp.Current())
        edge_exp = TopExp_Explorer(face, TopAbs_EDGE)
        while edge_exp.More():
            edge = cast_edge(edge_exp.Current())
            try:
                is_closed_fn = getattr(BRep_Tool, 'IsClosed_s', None) or getattr(BRep_Tool, 'IsClosed', None)
                if is_closed_fn is not None and is_closed_fn(edge, face):
                    if not any(edge.IsSame(existing) for existing in seam_edges):
                        seam_edges.append(edge)
            except Exception:
                pass
            edge_exp.Next()
        face_exp.Next()
    return seam_edges


def _nearest_subshape(shape, kind: str, point: Sequence[float], tolerance_mm: float):
    from OCP.TopExp import TopExp, TopExp_Explorer
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopoDS import TopoDS
    top_abs = TopAbs_EDGE if kind == "edge" else TopAbs_FACE
    cast = TopoDS.Edge_s if kind == "edge" and hasattr(TopoDS, "Edge_s") else (
        TopoDS.Face_s if kind == "face" and hasattr(TopoDS, "Face_s") else None
    )
    if cast is None:
        cast = TopoDS.Edge if kind == "edge" else TopoDS.Face

    # Build edge-to-face adjacency once per pick operation. This lets us ignore
    # periodic seam edges which otherwise win nearest-point ties at pocket rims.
    # Some OCP builds omit TopTools_IndexedDataMapOfShapeListOfShape; fall back
    # to scanning face edges with BRep_Tool.IsClosed_s when unavailable.
    edge_face_map = None
    fallback_seam_edges = None
    if kind == "edge":
        try:
            from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
            edge_face_map = TopTools_IndexedDataMapOfShapeListOfShape()
            map_fn = getattr(TopExp, "MapShapesAndAncestors_s", None) or getattr(TopExp, "MapShapesAndAncestors", None)
            if map_fn is None:
                raise AttributeError("TopExp.MapShapesAndAncestors unavailable")
            map_fn(shape, TopAbs_EDGE, TopAbs_FACE, edge_face_map)
        except (ImportError, AttributeError, TypeError, RuntimeError):
            edge_face_map = None
            fallback_seam_edges = _find_seam_edges_via_faces(shape)

    exp = TopExp_Explorer(shape, top_abs)
    best = None
    best_distance = math.inf
    nearest_seam_distance = math.inf
    while exp.More():
        candidate = cast(exp.Current())
        is_seam = False
        if kind == "edge":
            if edge_face_map is not None and edge_face_map.Contains(candidate):
                ancestors = edge_face_map.FindFromKey(candidate)
                is_seam = _edge_is_surface_seam(candidate, ancestors)
            elif fallback_seam_edges is not None:
                is_seam = any(candidate.IsSame(se) for se in fallback_seam_edges)
        if is_seam:
            seam_distance = _distance_vertex_to_shape(point, candidate)
            nearest_seam_distance = min(nearest_seam_distance, seam_distance)
            exp.Next()
            continue
        distance = _distance_vertex_to_shape(point, candidate)
        if distance < best_distance:
            best, best_distance = candidate, distance
        exp.Next()

    if best is None or best_distance > float(tolerance_mm):
        if kind == "edge" and nearest_seam_distance <= float(tolerance_mm):
            raise FeatureOperationError(
                "The picked line is a cylindrical surface seam, not a physical model edge. "
                "Select the circular pocket rim or another real edge instead."
            )
        raise FeatureOperationError(
            f"Could not resolve the selected {kind} to B-Rep topology (nearest distance {best_distance:.3f} mm; tolerance {tolerance_mm:.3f} mm)."
        )
    return best, best_distance


def resolve_edges(shape, points: Iterable[Sequence[float]], tolerance_mm: float = 8.0):
    points = list(points or [])
    if not points:
        raise FeatureOperationError("Select one or more model edges in Edge selection mode first.")
    edges = []
    for point in points:
        point = _finite_point(point, "Edge pick")
        edge, _ = _nearest_subshape(shape, "edge", point, tolerance_mm)
        # Deduplicate repeated picks by geometric midpoint/endpoints signature.
        if not any(edge.IsSame(existing) for existing in edges):
            edges.append(edge)
    return edges


def resolve_face(shape, point: Sequence[float], tolerance_mm: float = 8.0):
    point_array = _finite_point(point, "Face pick")
    face, _ = _nearest_subshape(shape, "face", point_array, tolerance_mm)
    return face


def apply_fillet(shape, edge_points, radius_mm: float):
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    radius = float(radius_mm)
    if not math.isfinite(radius) or radius <= 0:
        raise FeatureOperationError("Fillet radius must be greater than zero.")
    edges = resolve_edges(shape, edge_points)
    maker = BRepFilletAPI_MakeFillet(shape)
    try:
        for edge in edges:
            maker.Add(radius, edge)
        maker.Build()
        if not maker.IsDone():
            raise FeatureOperationError(
                "OpenCASCADE could not build this fillet. Reduce the radius or choose a different physical edge set."
            )
        result = maker.Shape()
    except FeatureOperationError:
        raise
    except Exception as exc:
        raise FeatureOperationError(
            "OpenCASCADE rejected the fillet on the selected edge set. The edge may be too short, "
            "already blended, or geometrically unable to accept this radius. The original solid was unchanged."
        ) from exc
    if not _shape_is_usable(result):
        raise FeatureOperationError("Fillet produced an invalid B-Rep; the original solid was left unchanged.")
    return result, len(edges)


def apply_chamfer(shape, edge_points, distance_mm: float):
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer
    distance = float(distance_mm)
    if not math.isfinite(distance) or distance <= 0:
        raise FeatureOperationError("Chamfer distance must be greater than zero.")
    edges = resolve_edges(shape, edge_points)
    maker = BRepFilletAPI_MakeChamfer(shape)
    try:
        for edge in edges:
            maker.Add(distance, edge)
        maker.Build()
        if not maker.IsDone():
            raise FeatureOperationError(
                "OpenCASCADE could not build this chamfer. Reduce the distance or choose a different physical edge set."
            )
        result = maker.Shape()
    except FeatureOperationError:
        raise
    except Exception as exc:
        raise FeatureOperationError(
            "OpenCASCADE rejected the chamfer on the selected edge set. The edge may be too short, "
            "already modified, or geometrically unable to accept this distance. The original solid was unchanged."
        ) from exc
    if not _shape_is_usable(result):
        raise FeatureOperationError("Chamfer produced an invalid B-Rep; the original solid was left unchanged.")
    return result, len(edges)


def _apply_shell_offset_fallback(shape, face, thickness: float):
    """Shell a solid when this OCP build does not expose TopTools_ListOfShape.

    The fallback is deliberately restricted to planar opening faces. It offsets
    the entire solid inward, subtracts that inner solid, then removes only the
    selected face's wall thickness to open the cavity. Curved opening faces are
    rejected rather than approximated.
    """
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
    from OCP.BRepOffset import BRepOffset_Mode
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.gp import gp_Dir, gp_Vec

    adaptor = BRepAdaptor_Surface(face, True)
    if adaptor.GetType() != GeomAbs_Plane:
        raise FeatureOperationError(
            "This OCP runtime lacks TopTools_ListOfShape. Its Shell fallback supports planar opening faces; choose a planar face or update the OCP runtime."
        )

    # Orient the selected face normal from the body's mass center toward the face.
    face_props = GProp_GProps()
    body_props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, face_props)
    BRepGProp.VolumeProperties_s(shape, body_props)
    face_center = face_props.CentreOfMass()
    body_center = body_props.CentreOfMass()
    axis_dir = adaptor.Plane().Axis().Direction()
    normal = np.asarray([axis_dir.X(), axis_dir.Y(), axis_dir.Z()], dtype=float)
    outward = np.asarray([
        face_center.X() - body_center.X(),
        face_center.Y() - body_center.Y(),
        face_center.Z() - body_center.Z(),
    ], dtype=float)
    if float(np.dot(normal, outward)) < 0.0:
        normal = -normal

    offset = BRepOffsetAPI_MakeOffsetShape()
    offset.PerformByJoin(shape, -thickness, 1e-3, BRepOffset_Mode.BRepOffset_Skin)
    if not offset.IsDone():
        raise FeatureOperationError("OpenCASCADE could not create the inward shell offset. Reduce wall thickness or choose another body.")
    inner = offset.Shape()
    if not _shape_is_usable(inner):
        raise FeatureOperationError("The inward offset is invalid; the original solid was left unchanged.")

    hollow = BRepAlgoAPI_Cut(shape, inner)
    hollow.Build()
    if not hollow.IsDone():
        raise FeatureOperationError("OpenCASCADE could not form the shell cavity; the original solid was left unchanged.")

    # Open just the selected cap: extending farther would cut the side walls too.
    opening_tool = BRepPrimAPI_MakePrism(
        face, gp_Vec(*(-normal * (thickness + 0.25)).tolist()), True
    )
    if not opening_tool.IsDone():
        raise FeatureOperationError("Could not construct the selected shell opening.")
    opened = BRepAlgoAPI_Cut(hollow.Shape(), opening_tool.Shape())
    opened.Build()
    if not opened.IsDone():
        raise FeatureOperationError("Could not remove the selected shell opening face.")
    result = opened.Shape()
    if not _shape_is_usable(result):
        raise FeatureOperationError("Shell fallback produced an invalid B-Rep; the original solid was left unchanged.")
    return result



def _make_ordered_closed_wire(edges, endpoint_tolerance_mm: float = 1e-4):
    """Try to chain selected edges into one closed wire, independent of pick order."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeWire
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool

    if not edges:
        return None
    if len(edges) == 1:
        maker = BRepBuilderAPI_MakeWire(edges[0])
        if maker.IsDone() and BRep_Tool.IsClosed_s(maker.Wire()):
            return maker.Wire()
        return None

    endpoint_pairs = []
    for edge in edges:
        curve = BRepAdaptor_Curve(edge)
        first = curve.Value(curve.FirstParameter())
        last = curve.Value(curve.LastParameter())
        endpoint_pairs.append((
            np.asarray([first.X(), first.Y(), first.Z()], dtype=float),
            np.asarray([last.X(), last.Y(), last.Z()], dtype=float),
        ))

    # Try every start edge and orientation; for each, greedily walk to the
    # nearest unused endpoint. This supports arbitrary DAG/viewport pick order.
    for start_index in range(len(edges)):
        for reverse_start in (False, True):
            start_edge = edges[start_index]
            if reverse_start:
                start_edge = TopoDS.Edge_s(start_edge.Reversed())
            ordered = [start_edge]
            used = {start_index}
            start_point = endpoint_pairs[start_index][1 if reverse_start else 0]
            current_point = endpoint_pairs[start_index][0 if reverse_start else 1]
            while len(used) < len(edges):
                best = None
                best_distance = float('inf')
                for index, (first, last) in enumerate(endpoint_pairs):
                    if index in used:
                        continue
                    d_first = float(np.linalg.norm(current_point - first))
                    d_last = float(np.linalg.norm(current_point - last))
                    if d_first < best_distance:
                        best = (index, False, first, last)
                        best_distance = d_first
                    if d_last < best_distance:
                        best = (index, True, last, first)
                        best_distance = d_last
                if best is None or best_distance > endpoint_tolerance_mm:
                    break
                index, reverse_edge, _near, next_point = best
                edge = edges[index]
                ordered.append(TopoDS.Edge_s(edge.Reversed()) if reverse_edge else edge)
                used.add(index)
                current_point = next_point
            if len(used) != len(edges) or float(np.linalg.norm(current_point - start_point)) > endpoint_tolerance_mm:
                continue
            maker = BRepBuilderAPI_MakeWire()
            try:
                for edge in ordered:
                    maker.Add(edge)
                if maker.IsDone() and BRep_Tool.IsClosed_s(maker.Wire()):
                    return maker.Wire()
            except Exception:
                continue
    return None


def surface_from_selected_edges(
    shape,
    edge_points: Iterable[Sequence[float]],
    *,
    ruled: bool = True,
    solid: bool = False,
):
    """Create a planar face from a closed edge ring or a ruled/lofted surface.

    A single closed edge (for example a circular rim), or multiple connected
    edges that close into a ring, becomes a filled face. Otherwise each picked
    edge is treated as an ordered section wire and passed to ThruSections.
    Open section wires produce a surface shell; closed section wires may form
    a solid when ``solid=True``.
    """
    from OCP.BRep import BRep_Tool
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeWire
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections

    edges = resolve_edges(shape, edge_points)
    if not edges:
        raise FeatureOperationError("Select a closed edge ring or at least two section edges.")

    ring_wire = _make_ordered_closed_wire(edges)
    if ring_wire is not None:
        try:
            face_maker = BRepBuilderAPI_MakeFace(ring_wire)
            if face_maker.IsDone():
                face = face_maker.Face()
                if _shape_is_usable(face):
                    return face, {"edge_count": len(edges), "result_kind": "closed_ring_face", "is_solid": False}
        except Exception:
            # A closed non-planar loop cannot be filled as a planar face; it
            # may still be a section, so continue to the loft validation below.
            pass

    if len(edges) < 2:
        raise FeatureOperationError(
            "One selected edge must be a closed planar ring. Select two or more edges to span a surface."
        )

    wires = []
    closed_sections = []
    for edge in edges:
        wire_maker = BRepBuilderAPI_MakeWire(edge)
        if not wire_maker.IsDone():
            raise FeatureOperationError("Could not build a valid section wire from one of the selected edges.")
        wire = wire_maker.Wire()
        wires.append(wire)
        closed_sections.append(bool(BRep_Tool.IsClosed_s(wire)))

    if solid and not all(closed_sections):
        raise FeatureOperationError(
            "A solid edge loft requires every selected section to be a closed wire. Use Ruled Surface for open edges, or turn off Create Solid Body."
        )

    maker = BRepOffsetAPI_ThruSections(bool(solid), bool(ruled), 1e-6)
    for wire in wires:
        maker.AddWire(wire)
    maker.Build()
    if not maker.IsDone():
        raise FeatureOperationError(
            "OpenCASCADE could not build a surface through those edges. Select two or more compatible section edges in their intended order."
        )
    result = maker.Shape()
    if not _shape_is_usable(result):
        raise FeatureOperationError("The selected edges produced an invalid surface/loft; no document geometry was changed.")
    return result, {
        "edge_count": len(edges),
        "result_kind": "solid_loft" if solid else ("ruled_surface" if ruled else "loft_surface"),
        "is_solid": bool(solid),
        "closed_sections": sum(1 for value in closed_sections if value),
    }


def apply_shell(shape, face_point, thickness_mm: float):
    thickness = float(thickness_mm)
    if not math.isfinite(thickness) or thickness <= 0:
        raise FeatureOperationError("Shell thickness must be greater than zero.")
    if not _shape_is_usable(shape):
        raise FeatureOperationError("The selected body is not a valid B-Rep solid.")
    face = resolve_face(shape, face_point)

    try:
        from OCP.TopTools import TopTools_ListOfShape
    except (ImportError, AttributeError, TypeError, RuntimeError):
        result = _apply_shell_offset_fallback(shape, face, thickness)
    else:
        from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeThickSolid
        from OCP.BRepOffset import BRepOffset_Mode
        remove_faces = TopTools_ListOfShape()
        remove_faces.Append(face)
        maker = BRepOffsetAPI_MakeThickSolid()
        maker.MakeThickSolidByJoin(shape, remove_faces, -thickness, 1e-3, BRepOffset_Mode.BRepOffset_Skin)
        maker.Build()
        if not maker.IsDone():
            raise FeatureOperationError("OpenCASCADE could not shell this solid. Try a smaller wall thickness or another opening face.")
        result = maker.Shape()

    if not _shape_is_usable(result):
        raise FeatureOperationError("Shell produced an invalid B-Rep; the original solid was left unchanged.")
    before_volume = _shape_volume(shape)
    after_volume = _shape_volume(result)
    if after_volume <= 0 or after_volume >= before_volume - max(1e-7, before_volume * 1e-10):
        raise FeatureOperationError("Shell did not remove material from the selected body; the original solid was left unchanged.")
    return result



def apply_draft_angle(shape, face_point, angle_deg: float, pull_direction: str = "+Z"):
    """Apply an OCC mold-draft operation to one selected planar face.

    The neutral plane is placed at the low/high body extent along the pull
    direction. The operation is exact B-Rep and rejects unsupported faces.
    """
    from OCP.BRepOffsetAPI import BRepOffsetAPI_DraftAngle
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from OCP.gp import gp_Dir, gp_Pnt, gp_Pln
    from src.core.occ_compat import bnd_box_limits

    angle = float(angle_deg)
    if not math.isfinite(angle) or abs(angle) < 1e-6 or abs(angle) > 30.0:
        raise FeatureOperationError("Draft angle must be between 0.001 and 30 degrees in magnitude.")
    if not _shape_is_usable(shape):
        raise FeatureOperationError("The selected body is not a valid B-Rep solid.")

    direction_map = {
        "+X": (1.0, 0.0, 0.0), "-X": (-1.0, 0.0, 0.0),
        "+Y": (0.0, 1.0, 0.0), "-Y": (0.0, -1.0, 0.0),
        "+Z": (0.0, 0.0, 1.0), "-Z": (0.0, 0.0, -1.0),
    }
    direction_key = str(pull_direction or "+Z").upper().replace(" ", "")
    if direction_key not in direction_map:
        raise FeatureOperationError("Pull direction must be one of +X, -X, +Y, -Y, +Z or -Z.")
    direction_tuple = direction_map[direction_key]
    direction = np.asarray(direction_tuple, dtype=float)
    face = resolve_face(shape, face_point)
    if BRepAdaptor_Surface(face, True).GetType() != GeomAbs_Plane:
        raise FeatureOperationError("Draft Angle currently requires a planar face. Select a planar side face.")

    bounds = Bnd_Box()
    add_bounds = getattr(BRepBndLib, "AddOptimal_s", BRepBndLib.Add_s)
    add_bounds(shape, bounds)
    xmin, ymin, zmin, xmax, ymax, zmax = bnd_box_limits(bounds)
    lows = (xmin, ymin, zmin)
    highs = (xmax, ymax, zmax)
    axis = next(i for i, value in enumerate(direction_tuple) if value)
    neutral_coordinate = lows[axis] if direction_tuple[axis] > 0 else highs[axis]
    neutral_origin = [0.0, 0.0, 0.0]
    neutral_origin[axis] = neutral_coordinate
    neutral_plane = gp_Pln(gp_Pnt(*neutral_origin), gp_Dir(*direction_tuple))

    maker = BRepOffsetAPI_DraftAngle(shape)
    maker.Add(face, gp_Dir(*direction_tuple), math.radians(angle), neutral_plane, True)
    if not maker.AddDone():
        raise FeatureOperationError("OpenCASCADE rejected the requested draft on that face and pull direction.")
    maker.Build()
    if not maker.IsDone():
        raise FeatureOperationError("OpenCASCADE could not complete the draft-angle operation.")
    result = maker.Shape()
    if not _shape_is_usable(result):
        raise FeatureOperationError("Draft Angle produced an invalid B-Rep; the original solid was left unchanged.")
    before_volume = _shape_volume(shape)
    after_volume = _shape_volume(result)
    if abs(after_volume - before_volume) <= max(1e-7, before_volume * 1e-10):
        raise FeatureOperationError("Draft Angle did not change the selected body. Check the selected face and neutral plane.")
    return result


def apply_hole(shape, face_point, face_normal, diameter_mm: float, depth_mm: float | None = None, through_all: bool = False):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from src.core.occ_compat import bnd_box_limits
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    from OCP.gp import gp_Pnt, gp_Dir, gp_Ax2

    diameter = float(diameter_mm)
    if not math.isfinite(diameter) or diameter <= 0:
        raise FeatureOperationError("Hole diameter must be greater than zero.")
    point = _finite_point(face_point, "Hole center")
    normal = _finite_point(face_normal, "Face normal")
    nlen = float(np.linalg.norm(normal))
    if nlen < 1e-8:
        raise FeatureOperationError("Selected face has no usable normal direction.")
    normal /= nlen
    if not _shape_is_usable(shape):
        raise FeatureOperationError("The selected body is not a valid B-Rep solid.")
    resolve_face(shape, point)

    # Orient the drill direction outwards from the body. Ray-picked triangle
    # normals can be reversed by imported mesh winding, so don't trust their
    # sign without checking against the solid's volume centroid.
    mass_props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, mass_props)
    center = mass_props.CentreOfMass()
    center_vec = np.asarray([center.X(), center.Y(), center.Z()], dtype=float)
    if float(np.dot(normal, point - center_vec)) < 0.0:
        normal = -normal

    # Start just outside the selected face, then cut into the body.
    start = point + normal * 0.2
    inward = -normal
    if through_all:
        bounds = Bnd_Box()
        add_bounds = getattr(BRepBndLib, "AddOptimal_s", BRepBndLib.Add_s)
        add_bounds(shape, bounds)
        xmin, ymin, zmin, xmax, ymax, zmax = bnd_box_limits(bounds)
        length = math.sqrt((xmax-xmin)**2 + (ymax-ymin)**2 + (zmax-zmin)**2) * 2.0 + 2.0
    else:
        length = float(depth_mm if depth_mm is not None else 30.0)
        if not math.isfinite(length) or length <= 0:
            raise FeatureOperationError("Hole depth must be greater than zero.")
    axis = gp_Ax2(gp_Pnt(*[float(v) for v in start]), gp_Dir(*inward.tolist()))
    cutter = BRepPrimAPI_MakeCylinder(axis, diameter * 0.5, length).Shape()
    cut = BRepAlgoAPI_Cut(shape, cutter)
    cut.Build()
    if not cut.IsDone():
        raise FeatureOperationError("OpenCASCADE could not complete the hole cut.")
    result = cut.Shape()
    if not _shape_is_usable(result):
        raise FeatureOperationError("Hole cut produced an invalid or empty B-Rep; the original solid was left unchanged.")

    # A Boolean cut may be technically valid while missing the body entirely.
    # Verify an actual volume reduction before reporting success.
    before_volume = float(mass_props.Mass())
    after_volume = _shape_volume(result)
    minimum_removed = max(1e-7, before_volume * 1e-10)
    if after_volume <= 0 or after_volume >= before_volume - minimum_removed:
        raise FeatureOperationError("The drill did not intersect the selected body. Check the face point, normal, diameter and depth; no geometry was changed.")
    return result


def tessellate_shape(shape, linear_deflection: float = 0.35, angular_deflection: float = 0.35):
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS

    BRepMesh_IncrementalMesh(shape, float(linear_deflection), False, float(angular_deflection), True)
    vertices, triangles, offset = [], [], 0
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = TopoDS.Face_s(exp.Current()) if hasattr(TopoDS, "Face_s") else TopoDS.Face(exp.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc) if hasattr(BRep_Tool, "Triangulation_s") else BRep_Tool.Triangulation(face, loc)
        if tri is not None and tri.NbTriangles() > 0:
            trsf = loc.Transformation()
            for i in range(1, tri.NbNodes() + 1):
                p = tri.Node(i).Transformed(trsf)
                vertices.append((p.X(), p.Y(), p.Z()))
            for i in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(i).Get()
                triangles.append((offset + a - 1, offset + b - 1, offset + c - 1))
            offset += tri.NbNodes()
        exp.Next()
    if not vertices or not triangles:
        raise FeatureOperationError("Feature result could not be tessellated for viewport display.")
    pos = np.asarray(vertices, dtype=np.float32)
    faces = np.asarray(triangles, dtype=np.uint32)
    fn = np.cross(pos[faces[:, 1]] - pos[faces[:, 0]], pos[faces[:, 2]] - pos[faces[:, 0]])
    normals = np.zeros_like(pos, dtype=np.float32)
    np.add.at(normals, faces[:, 0], fn)
    np.add.at(normals, faces[:, 1], fn)
    np.add.at(normals, faces[:, 2], fn)
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.divide(normals, np.where(lengths > 1e-8, lengths, 1.0)).astype(np.float32)
    uv = np.zeros((len(pos), 2), dtype=np.float32)
    return np.hstack([pos, normals, uv]).astype(np.float32), faces.reshape(-1)


def shape_metrics(shape):
    from OCP.Bnd import Bnd_Box
    from src.core.occ_compat import bnd_box_limits
    from OCP.BRepBndLib import BRepBndLib
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    bounds = Bnd_Box()
    add_bounds = getattr(BRepBndLib, "AddOptimal_s", BRepBndLib.Add_s)
    add_bounds(shape, bounds)
    xmin, ymin, zmin, xmax, ymax, zmax = bnd_box_limits(bounds)
    volume_props = GProp_GProps(); BRepGProp.VolumeProperties_s(shape, volume_props)
    area_props = GProp_GProps(); BRepGProp.SurfaceProperties_s(shape, area_props)
    dims = (max(0.1, xmax-xmin), max(0.1, ymax-ymin), max(0.1, zmax-zmin))
    center = ((xmin+xmax)*0.5, (ymin+ymax)*0.5, (zmin+zmax)*0.5)
    return dims, max(0.0, volume_props.Mass()) / 1000.0, max(0.0, area_props.Mass()) / 100.0, center


def _intersect_triangle_with_plane(p0, p1, p2, axis_idx: int, offset: float, eps: float = 1e-6):
    """Return a pair of 3D intersection points where triangle (p0,p1,p2) crosses axis=offset."""
    pts = (p0, p1, p2)
    dists = (float(p0[axis_idx]) - offset, float(p1[axis_idx]) - offset, float(p2[axis_idx]) - offset)
    hits = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        da, db = dists[a], dists[b]
        if abs(da) <= eps and abs(db) <= eps:
            # Edge lies on plane; emit both endpoints directly
            return (pts[a], pts[b])
        if (da > eps and db < -eps) or (da < -eps and db > eps):
            t = da / (da - db)
            pa, pb = pts[a], pts[b]
            hits.append([
                float(pa[0] + t * (pb[0] - pa[0])),
                float(pa[1] + t * (pb[1] - pa[1])),
                float(pa[2] + t * (pb[2] - pa[2])),
            ])
        elif abs(da) <= eps:
            hits.append([float(pts[a][0]), float(pts[a][1]), float(pts[a][2])])
    # Deduplicate near-identical vertex hits
    unique = []
    for h in hits:
        if not any(
            abs(h[0] - u[0]) <= 1e-5 and abs(h[1] - u[1]) <= 1e-5 and abs(h[2] - u[2]) <= 1e-5
            for u in unique
        ):
            unique.append(h)
    if len(unique) >= 2:
        return (unique[0], unique[1])
    return None


def compute_cross_section_wireframe(part, axis: str, offset_mm: float):
    """Compute wireframe line-segment geometry slicing ``part`` at ``axis = offset_mm``.

    Returns ``(vertices_f32_Nx8, indices_u32_2K)`` where every pair of consecutive
    indices defines one line segment for WebGL ``gl.LINES`` rendering.
    Tries exact mesh-plane intersection on ``part.mesh_vertices``/``mesh_indices``
    with optional B-Rep sectioning via OpenCASCADE when available.
    """
    import numpy as np

    axis_upper = str(axis or "Z").upper()
    if axis_upper not in ("X", "Y", "Z"):
        raise FeatureOperationError("Cross-section axis must be X, Y or Z.")
    offset = float(offset_mm)
    if not math.isfinite(offset):
        raise FeatureOperationError("Cross-section offset must be finite.")
    axis_idx = {"X": 0, "Y": 1, "Z": 2}[axis_upper]
    normal = [1.0 if i == axis_idx else 0.0 for i in range(3)]

    segments = []

    # 1. Try exact OpenCASCADE B-Rep section when an occ_shape is present.
    occ_shape = getattr(part, "occ_shape", None)
    if occ_shape is not None:
        try:
            from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
            from OCP.BRepAdaptor import BRepAdaptor_Curve
            from OCP.TopAbs import TopAbs_EDGE
            from OCP.TopExp import TopExp_Explorer
            from OCP.TopoDS import TopoDS
            from OCP.gp import gp_Dir, gp_Pln, gp_Pnt

            origin = gp_Pnt(offset if axis_idx == 0 else 0.0, offset if axis_idx == 1 else 0.0, offset if axis_idx == 2 else 0.0)
            direction = gp_Dir(normal[0], normal[1], normal[2])
            section = BRepAlgoAPI_Section(occ_shape, gp_Pln(origin, direction), False)
            section.Build()
            if section.IsDone():
                sec_shape = section.Shape()
                cast_edge = TopoDS.Edge_s if hasattr(TopoDS, "Edge_s") else TopoDS.Edge
                exp = TopExp_Explorer(sec_shape, TopAbs_EDGE)
                while exp.More():
                    edge = cast_edge(exp.Current())
                    curve = BRepAdaptor_Curve(edge)
                    u0, u1 = float(curve.FirstParameter()), float(curve.LastParameter())
                    if math.isfinite(u0) and math.isfinite(u1) and u1 > u0:
                        steps = 24
                        prev = curve.Value(u0)
                        prev_pt = [float(prev.X()), float(prev.Y()), float(prev.Z())]
                        for s in range(1, steps + 1):
                            u = u0 + (u1 - u0) * (s / steps)
                            cur = curve.Value(u)
                            cur_pt = [float(cur.X()), float(cur.Y()), float(cur.Z())]
                            segments.append((prev_pt, cur_pt))
                            prev_pt = cur_pt
                    exp.Next()
        except Exception:
            segments = []

    # 2. Triangle-mesh plane intersection fallback (always works, including STL/OBJ/primitives).
    if not segments:
        verts = getattr(part, "mesh_vertices", None)
        indices = getattr(part, "mesh_indices", None)
        if verts is None and hasattr(part, "generate_mesh"):
            try:
                verts, indices = part.generate_mesh()
            except Exception:
                verts, indices = None, None
        if verts is not None and len(verts) >= 3:
            v_arr = np.asarray(verts, dtype=np.float32)
            if v_arr.ndim == 2 and v_arr.shape[1] >= 3:
                pos = v_arr[:, :3]
                if indices is not None and len(indices) >= 3:
                    idx = np.asarray(indices, dtype=np.int64).reshape(-1)
                    tri_count = len(idx) // 3
                    for t in range(tri_count):
                        i0, i1, i2 = int(idx[3 * t]), int(idx[3 * t + 1]), int(idx[3 * t + 2])
                        seg = _intersect_triangle_with_plane(pos[i0], pos[i1], pos[i2], axis_idx, offset)
                        if seg is not None:
                            segments.append(seg)
                else:
                    tri_count = len(pos) // 3
                    for t in range(tri_count):
                        seg = _intersect_triangle_with_plane(pos[3 * t], pos[3 * t + 1], pos[3 * t + 2], axis_idx, offset)
                        if seg is not None:
                            segments.append(seg)

    if not segments:
        return np.zeros((0, 8), dtype=np.float32), np.zeros((0,), dtype=np.uint32)

    out_verts = np.zeros((len(segments) * 2, 8), dtype=np.float32)
    out_indices = np.arange(len(segments) * 2, dtype=np.uint32)
    for i, (pa, pb) in enumerate(segments):
        row = i * 2
        out_verts[row, 0:3] = pa
        out_verts[row, 3:6] = normal
        out_verts[row + 1, 0:3] = pb
        out_verts[row + 1, 3:6] = normal
    return out_verts, out_indices
