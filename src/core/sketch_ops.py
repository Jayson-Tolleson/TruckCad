"""Planar draft-sketch persistence and exact OCC profile extrusion helpers."""
from __future__ import annotations

import math
from typing import Any, Iterable

import numpy as np


class SketchOperationError(RuntimeError):
    pass


def _entity_kind(entity: dict[str, Any]) -> str:
    """Normalize sketch entity names from current and legacy GUI versions."""
    kind = str(entity.get("kind", "LINE")).upper()
    return {"RECTANGLE": "RECT"}.get(kind, kind)


def _plane_basis(plane: dict[str, Any]):
    origin = np.asarray(plane.get("origin") or plane.get("center") or [0, 0, 0], dtype=float)
    normal = np.asarray(plane.get("normal") or [0, 0, 1], dtype=float)
    u = np.asarray(plane.get("u") or [1, 0, 0], dtype=float)
    v = np.asarray(plane.get("v") or [0, 1, 0], dtype=float)
    if origin.shape != (3,) or normal.shape != (3,) or u.shape != (3,) or v.shape != (3,):
        raise SketchOperationError("Sketch plane basis must contain 3D origin, normal, U and V vectors.")
    nl = np.linalg.norm(normal); ul = np.linalg.norm(u); vl = np.linalg.norm(v)
    if min(nl, ul, vl) < 1e-8:
        raise SketchOperationError("Sketch plane basis contains a zero-length vector.")
    normal /= nl; u /= ul; v /= vl
    if abs(float(np.dot(normal, u))) > 1e-3 or abs(float(np.dot(normal, v))) > 1e-3:
        raise SketchOperationError("Sketch plane U/V axes must lie in the plane perpendicular to its normal.")
    # Normalize handedness while preserving the user's normal and U direction.
    v_expected = np.cross(normal, u)
    if np.linalg.norm(v_expected) > 1e-8:
        v_expected /= np.linalg.norm(v_expected)
        if np.dot(v_expected, v) < 0:
            v = -v_expected
        else:
            v = v_expected
    return origin, normal, u, v



def datum_plane_definition(orientation: str, offset_mm: float = 0.0):
    """Return an oriented display transform and right-handed sketch basis.

    The visible datum-plane primitive is a thin XZ slab with local +Y normal.
    These transforms rotate that native slab onto the requested world plane.
    """
    orientation = str(orientation or "XY").upper()
    offset = float(offset_mm)
    if not math.isfinite(offset):
        raise SketchOperationError("Datum plane offset must be a finite number.")
    definitions = {
        "XY": {
            "rotation_deg": [90.0, 0.0, 0.0],
            "origin": [0.0, 0.0, offset],
            "normal": [0.0, 0.0, 1.0],
            "u": [1.0, 0.0, 0.0],
            "v": [0.0, 1.0, 0.0],
        },
        "XZ": {
            "rotation_deg": [0.0, 0.0, 0.0],
            "origin": [0.0, offset, 0.0],
            "normal": [0.0, 1.0, 0.0],
            "u": [1.0, 0.0, 0.0],
            "v": [0.0, 0.0, -1.0],
        },
        "YZ": {
            "rotation_deg": [0.0, 0.0, -90.0],
            "origin": [offset, 0.0, 0.0],
            "normal": [1.0, 0.0, 0.0],
            "u": [0.0, -1.0, 0.0],
            "v": [0.0, 0.0, -1.0],
        },
    }
    if orientation not in definitions:
        raise SketchOperationError("Datum plane orientation must be XY, XZ or YZ.")
    result = definitions[orientation]
    return {
        "name": orientation,
        "label": f"{orientation} Datum Plane",
        "origin": list(result["origin"]),
        "center": list(result["origin"]),
        "normal": list(result["normal"]),
        "u": list(result["u"]),
        "v": list(result["v"]),
        "rotation_deg": list(result["rotation_deg"]),
        "offset_mm": offset,
    }

def _world(origin, u, v, uv):
    return origin + u * float(uv[0]) + v * float(uv[1])


def _entity_path(entity: dict[str, Any], circle_segments: int = 64):
    kind = _entity_kind(entity)
    if kind == "LINE":
        return [[entity["u0"], entity["v0"]], [entity["u1"], entity["v1"]]], False
    if kind in ("RECT", "SQUARE"):
        u0, v0, u1, v1 = map(float, (entity["u0"], entity["v0"], entity["u1"], entity["v1"]))
        if kind == "SQUARE":
            du, dv = u1 - u0, v1 - v0
            side = min(abs(du), abs(dv))
            u1 = u0 + math.copysign(side, du if abs(du) > 1e-9 else 1.0)
            v1 = v0 + math.copysign(side, dv if abs(dv) > 1e-9 else 1.0)
        return [[u0, v0], [u1, v0], [u1, v1], [u0, v1], [u0, v0]], True
    if kind == "CIRCLE":
        u0, v0 = float(entity["u0"]), float(entity["v0"])
        radius = math.hypot(float(entity["u1"]) - u0, float(entity["v1"]) - v0)
        if radius < 0.1:
            raise SketchOperationError("Circle radius must be at least 0.1 mm.")
        points = [[u0 + radius * math.cos(2 * math.pi * i / circle_segments), v0 + radius * math.sin(2 * math.pi * i / circle_segments)] for i in range(circle_segments)]
        points.append(points[0])
        return points, True
    if kind in ("POLYLINE", "POLYGON"):
        pts = entity.get("pts") or []
        if len(pts) < 2:
            raise SketchOperationError("Polyline requires at least two points.")
        points = [[float(p[0]), float(p[1])] for p in pts]
        closed = bool(entity.get("closed")) or (len(points) >= 3 and np.linalg.norm(np.asarray(points[0])-np.asarray(points[-1])) < 1e-5)
        if closed and np.linalg.norm(np.asarray(points[0])-np.asarray(points[-1])) >= 1e-5:
            points.append(points[0])
        return points, closed
    if kind == "ARC":
        u0, v0 = float(entity["u0"]), float(entity["v0"])
        radius = math.hypot(float(entity["u1"]) - u0, float(entity["v1"]) - v0)
        return [[u0 + radius * math.cos(math.pi * i / 32), v0 + radius * math.sin(math.pi * i / 32)] for i in range(33)], False
    raise SketchOperationError(f"Unsupported draft entity type: {kind}.")


def build_sketch_display_mesh(entities: Iterable[dict[str, Any]], plane: dict[str, Any], line_width_mm: float = 0.8):
    origin, normal, u, v = _plane_basis(plane)
    verts, indices = [], []
    half_width = max(0.1, float(line_width_mm) * 0.5)
    for entity in entities:
        path, closed = _entity_path(entity)
        if len(path) < 2:
            continue
        for a_uv, b_uv in zip(path[:-1], path[1:]):
            a = _world(origin, u, v, a_uv); b = _world(origin, u, v, b_uv)
            direction = b - a
            length = np.linalg.norm(direction)
            if length < 1e-5:
                continue
            side = np.cross(normal, direction / length)
            side_len = np.linalg.norm(side)
            if side_len < 1e-8:
                continue
            side = side / side_len * half_width
            quad = [a-side, a+side, b+side, b-side]
            base = len(verts)
            for point in quad:
                verts.append([*point.tolist(), *normal.tolist(), 0.0, 0.0])
            indices.extend([base, base+1, base+2, base, base+2, base+3])
    if not verts:
        raise SketchOperationError("No drawable sketch entities were supplied.")
    return np.asarray(verts, dtype=np.float32), np.asarray(indices, dtype=np.uint32), _plane_basis(plane)


def extrude_sketch_profiles(entities: Iterable[dict[str, Any]], plane: dict[str, Any], distance_mm: float):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    from OCP.gp import gp_Pnt, gp_Dir, gp_Ax2, gp_Circ, gp_Vec
    from OCP.BRepCheck import BRepCheck_Analyzer

    distance = float(distance_mm)
    if not math.isfinite(distance) or abs(distance) < 0.1:
        raise SketchOperationError("Extrusion distance must be at least 0.1 mm in magnitude.")
    origin, normal, u, v = _plane_basis(plane)
    solids = []
    for entity in entities:
        kind = _entity_kind(entity)
        if kind == "CIRCLE":
            u0, v0 = float(entity["u0"]), float(entity["v0"])
            radius = math.hypot(float(entity["u1"])-u0, float(entity["v1"])-v0)
            if radius < 0.1:
                continue
            center = _world(origin, u, v, [u0, v0])
            ax2 = gp_Ax2(gp_Pnt(*center.tolist()), gp_Dir(*normal.tolist()), gp_Dir(*u.tolist()))
            circle = gp_Circ(ax2, radius)
            edge = BRepBuilderAPI_MakeEdge(circle).Edge()
            wire = BRepBuilderAPI_MakeWire(edge).Wire()
            face_maker = BRepBuilderAPI_MakeFace(wire)
            if not face_maker.IsDone():
                raise SketchOperationError("Could not create a planar face from the circle profile.")
            profile = face_maker.Face()
        elif kind in ("RECT", "SQUARE", "POLYLINE", "POLYGON"):
            path, closed = _entity_path(entity)
            if not closed:
                continue
            poly = BRepBuilderAPI_MakePolygon()
            for uvp in path:
                p = _world(origin, u, v, uvp)
                poly.Add(gp_Pnt(*p.tolist()))
            if np.linalg.norm(np.asarray(path[0])-np.asarray(path[-1])) > 1e-5:
                p = _world(origin, u, v, path[0])
                poly.Add(gp_Pnt(*p.tolist()))
            poly.Close()
            if not poly.IsDone():
                raise SketchOperationError("Could not create a closed wire from the selected sketch profile.")
            face_maker = BRepBuilderAPI_MakeFace(poly.Wire())
            if not face_maker.IsDone():
                raise SketchOperationError("The sketch profile is not planar or is self-intersecting.")
            profile = face_maker.Face()
        else:
            continue
        prism = BRepPrimAPI_MakePrism(profile, gp_Vec(*(normal * distance).tolist()), True)
        if not prism.IsDone():
            raise SketchOperationError(f"OpenCASCADE could not extrude the {kind.lower()} profile.")
        result = prism.Shape()
        if result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
            raise SketchOperationError(f"The {kind.lower()} extrusion produced invalid geometry.")
        solids.append(result)

    if not solids:
        raise SketchOperationError("No closed sketch profiles are available to extrude. Close a rectangle, circle or polygon first.")
    if len(solids) == 1:
        return solids[0]
    compound = TopoDS_Compound()
    builder = BRep_Builder(); builder.MakeCompound(compound)
    for solid in solids:
        builder.Add(compound, solid)
    return compound


def pocket_sketch_profiles(
    body_shape,
    entities: Iterable[dict[str, Any]],
    plane: dict[str, Any],
    depth_mm: float = 30.0,
    through_all: bool = False,
    reverse_direction: bool = False,
):
    """Cut closed planar sketch profiles from a solid using an exact OCC boolean.

    The sketch normal is oriented away from the body's volume centroid. The
    default pocket direction is into the body; a small lead-in avoids a
    coincident cutter cap at the support face. Open curves cannot create a
    pocket by themselves.
    """
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from src.core.occ_compat import bnd_box_limits
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.BRepCheck import BRepCheck_Analyzer

    if body_shape is None or body_shape.IsNull() or not BRepCheck_Analyzer(body_shape).IsValid():
        raise SketchOperationError("Pocket target must be a valid B-Rep solid.")

    try:
        origin, normal, _u, _v = _plane_basis(plane)
    except (TypeError, ValueError) as exc:
        raise SketchOperationError(f"Pocket sketch plane is invalid: {exc}") from exc

    mass_props = GProp_GProps()
    BRepGProp.VolumeProperties_s(body_shape, mass_props)
    center = mass_props.CentreOfMass()
    center_vec = np.asarray([center.X(), center.Y(), center.Z()], dtype=float)
    if float(np.dot(normal, origin - center_vec)) < 0.0:
        normal = -normal

    bounds = Bnd_Box()
    add_bounds = getattr(BRepBndLib, "AddOptimal_s", BRepBndLib.Add_s)
    add_bounds(body_shape, bounds)
    xmin, ymin, zmin, xmax, ymax, zmax = bnd_box_limits(bounds)
    diagonal = math.sqrt((xmax - xmin) ** 2 + (ymax - ymin) ** 2 + (zmax - zmin) ** 2)
    if through_all:
        distance = max(1.0, diagonal * 2.0 + 2.0)
    else:
        distance = float(depth_mm)
        if not math.isfinite(distance) or distance <= 0.0:
            raise SketchOperationError("Pocket depth must be a finite value greater than zero.")

    epsilon = max(0.05, min(0.5, diagonal * 1e-4))
    if reverse_direction:
        cutter_origin = origin - normal * epsilon
        signed_distance = distance
    else:
        cutter_origin = origin + normal * epsilon
        signed_distance = -distance

    cutter_plane = dict(plane)
    cutter_plane["origin"] = cutter_origin.astype(float).tolist()
    cutter_plane["center"] = cutter_plane["origin"]
    cutter_plane["normal"] = normal.astype(float).tolist()

    cutter = extrude_sketch_profiles(entities, cutter_plane, signed_distance)
    cut = BRepAlgoAPI_Cut(body_shape, cutter)
    cut.Build()
    if not cut.IsDone():
        raise SketchOperationError("OpenCASCADE could not complete the sketch pocket cut.")
    result = cut.Shape()
    if result is None or result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
        raise SketchOperationError("Pocket produced an invalid B-Rep; the original body was left unchanged.")

    after_props = GProp_GProps()
    BRepGProp.VolumeProperties_s(result, after_props)
    before_volume = float(mass_props.Mass())
    after_volume = float(after_props.Mass())
    minimum_removed = max(1e-7, before_volume * 1e-10)
    if after_volume <= 0.0 or after_volume >= before_volume - minimum_removed:
        raise SketchOperationError(
            "The sketch profile did not intersect the target body. Check sketch placement, direction and depth; no geometry was changed."
        )
    return result, before_volume - after_volume


def register_draft_objects(
    sketch_part,
    entities: Iterable[dict[str, Any]],
    plane: dict[str, Any],
    *,
    provisional: bool = False,
):
    """Register each committed 2D sketch entity as an editable DAG child.

    Draft nodes intentionally remain metadata/features beneath the sketch part;
    the sketch display mesh remains the single lightweight viewport object.
    Closed profiles carry their source entity and plane basis so downstream
    features such as Pocket can resolve the exact profile without re-projecting
    display geometry.
    """
    from src.core.document import FeatureNode

    created = []
    base_dependency = f"feat_{sketch_part.part_id}"
    for index, entity in enumerate(entities):
        kind = _entity_kind(entity)
        _path, closed = _entity_path(entity)
        if kind == "RECT":
            try:
                w = abs(float(entity["u1"]) - float(entity["u0"]))
                h = abs(float(entity["v1"]) - float(entity["v0"]))
                draft_type = "DRAFT_SQUARE" if abs(w - h) <= 1e-5 else "DRAFT_RECTANGLE"
            except (KeyError, TypeError, ValueError):
                draft_type = "DRAFT_RECTANGLE"
        else:
            draft_type = {
                "SQUARE": "DRAFT_SQUARE",
                "CIRCLE": "DRAFT_CIRCLE",
                "LINE": "DRAFT_LINE",
                "POLYLINE": "DRAFT_POLYGON" if closed else "DRAFT_POLYLINE",
                "POLYGON": "DRAFT_POLYGON",
                "ARC": "DRAFT_ARC",
            }.get(kind, "DRAFT_UNKNOWN")
        feature_id = f"draft_{sketch_part.part_id}_{index + 1:03d}"
        label = draft_type.removeprefix("DRAFT_").replace("_", " ").title()
        if label == "Rectangle":
            try:
                w = abs(float(entity["u1"]) - float(entity["u0"]))
                h = abs(float(entity["v1"]) - float(entity["v0"]))
                if abs(w - h) <= 1e-5:
                    label = "Square"
            except (KeyError, TypeError, ValueError):
                pass
        sketch_part.feature_dag.add_feature(FeatureNode(
            feature_id=feature_id,
            name=f"{label} {index + 1}",
            feature_type=draft_type,
            parameters={
                "entity_index": index,
                "entity": dict(entity),
                "plane": dict(plane),
                "closed": bool(closed),
                "profile_eligible": bool(closed and kind in ("RECT", "SQUARE", "CIRCLE", "POLYLINE", "POLYGON")),
                "provisional": bool(provisional),
            },
            dependencies=[base_dependency],
        ))
        created.append(feature_id)

    sketch_part.params["draft_object_ids"] = created
    sketch_part.params["draft_object_count"] = len(created)
    sketch_part.params["closed_profile_count"] = sum(
        1 for node in sketch_part.feature_dag.nodes.values()
        if node.feature_type.startswith("DRAFT_") and node.parameters.get("profile_eligible")
    )
    return created, int(sketch_part.params["closed_profile_count"])


def _normalize_sketch_entities(entities):
    if not entities:
        raise SketchOperationError("No sketch entities were supplied. Draw a circle, rectangle, line or other entity first.")
    normalized = []
    for index, entity in enumerate(entities):
        if not isinstance(entity, dict):
            raise SketchOperationError(f"Sketch entity {index + 1} must be an object with a supported drawing kind.")
        record = dict(entity, kind=_entity_kind(entity))
        # Validate the path while the session is still provisional. This keeps
        # malformed/zero-size entities out of both the DAG and the saved sketch.
        path, _closed = _entity_path(record)
        if len(path) < 2:
            raise SketchOperationError(f"Sketch entity {index + 1} contains no usable geometry.")
        normalized.append(record)
    return normalized


def _sketch_part_geometry(entities, plane):
    vertices, indices, basis = build_sketch_display_mesh(entities, plane)
    if vertices is None or len(vertices) == 0 or indices is None or len(indices) == 0:
        raise SketchOperationError("The sketch produced no display geometry; nothing was saved.")
    world_positions = np.asarray(vertices[:, :3], dtype=float)
    bbox_min = world_positions.min(axis=0)
    bbox_max = world_positions.max(axis=0)
    dimensions = tuple(float(max(0.1, hi - lo)) for lo, hi in zip(bbox_min, bbox_max))
    origin, normal, u_axis, v_axis = basis
    plane_record = {
        "name": str(plane.get("name") or plane.get("label") or "Custom Plane"),
        "origin": origin.astype(float).tolist(),
        "center": origin.astype(float).tolist(),
        "normal": normal.astype(float).tolist(),
        "u": u_axis.astype(float).tolist(),
        "v": v_axis.astype(float).tolist(),
    }
    return vertices, indices, dimensions, plane_record


def _find_sketch_session(document, session_id):
    return next((
        part for part in document.parts.values()
        if str((part.params or {}).get("sketch_session_id") or "") == str(session_id)
        and (part.params or {}).get("is_parametric_sketch")
    ), None)


def sync_sketch_session_to_document(
    document,
    session_id: str,
    entities,
    plane: dict[str, Any],
    sketch_name: str = "Sketch In Progress",
):
    """Upsert an editable, provisional sketch part and its live Draft DAG children.

    The part is present in the authoritative document/DAG immediately after a
    drawing gesture completes, but its display mesh stays hidden while the
    interactive sketch canvas owns the preview. Commit hardens the same nodes;
    Cancel removes the entire provisional part.
    """
    session_id = str(session_id or "").strip()
    if not session_id or len(session_id) > 128:
        raise SketchOperationError("A valid sketch session ID is required.")
    normalized = _normalize_sketch_entities(entities)
    vertices, indices, dimensions, plane_record = _sketch_part_geometry(normalized, plane)

    sketch_part = _find_sketch_session(document, session_id)
    if sketch_part is None:
        sketch_part = document.add_part(
            name=str(sketch_name or "Sketch In Progress"),
            dimensions_mm=dimensions,
            volume_cm3=0.0,
            surface_area_cm2=0.0,
            mesh_type="sketch",
            params={},
            position_mm=[0.0, 0.0, 0.0],
        )
    else:
        # Replace only Draft children from this session. The parent primitive
        # feature node remains stable, and children are regenerated in order.
        stale_ids = [
            feature_id for feature_id, node in sketch_part.feature_dag.nodes.items()
            if node.feature_type.startswith("DRAFT_")
        ]
        for feature_id in stale_ids:
            sketch_part.feature_dag.nodes.pop(feature_id, None)
        sketch_part.feature_dag._topological_sort()
        sketch_part.name = str(sketch_name or sketch_part.name)

    sketch_part.dimensions_mm = dimensions
    sketch_part.volume_cm3 = 0.0
    sketch_part.surface_area_cm2 = 0.0
    sketch_part.position_mm = [0.0, 0.0, 0.0]
    sketch_part.mesh_type = "sketch"
    sketch_part.mesh_vertices = np.ascontiguousarray(vertices, dtype=np.float32)
    sketch_part.mesh_indices = np.ascontiguousarray(indices, dtype=np.uint32)
    sketch_part.visible = False
    sketch_part.params.update({
        "is_parametric_sketch": True,
        "is_sketch_session": True,
        "sketch_session_id": session_id,
        "sketch_provisional": True,
        "sketch_status": "IN_PROGRESS",
        "sketch_entities_uv": [dict(entity) for entity in normalized],
        "sketch_plane": plane_record,
        "draft_object_ids": [],
        "draft_object_count": 0,
        "closed_profile_count": 0,
        "color_hex": "#f59e0b",
        "opacity": 0.55,
    })
    draft_object_ids, closed_profile_count = register_draft_objects(
        sketch_part, normalized, plane_record, provisional=True
    )

    serialized = document.to_dict()["parts"][sketch_part.part_id]["features"]
    serialized_drafts = [f for f in serialized if str(f.get("type", "")).startswith("DRAFT_")]
    if len(serialized_drafts) != len(normalized):
        raise SketchOperationError(
            f"Live DAG update was incomplete ({len(serialized_drafts)}/{len(normalized)} Draft Objects)."
        )
    document.mutate_sequence()
    return sketch_part, draft_object_ids, closed_profile_count


def finalize_sketch_session(document, session_id: str, parent_plane_id: str | None = None):
    """Harden a provisional sketch session without replacing its DAG identities."""
    sketch_part = _find_sketch_session(document, session_id)
    if sketch_part is None:
        raise SketchOperationError("The provisional sketch session no longer exists. Draw an entity again before committing.")
    draft_nodes = [
        node for node in sketch_part.feature_dag.nodes.values()
        if node.feature_type.startswith("DRAFT_")
    ]
    if not draft_nodes:
        raise SketchOperationError("The sketch has no Draft Objects to commit.")

    sketch_part.params["sketch_provisional"] = False
    sketch_part.params["sketch_status"] = "COMMITTED"
    sketch_part.params.pop("sketch_session_id", None)
    sketch_part.params["color_hex"] = "#38bdf8"
    sketch_part.params["opacity"] = 1.0
    sketch_part.visible = True
    for node in draft_nodes:
        node.parameters["provisional"] = False

    # Hide only a dedicated datum/draft plane. A face-based sketch must never
    # hide the solid body that supplied its support face.
    if parent_plane_id:
        support = document.parts.get(str(parent_plane_id))
        if support and (
            (support.params or {}).get("is_sketch_plane")
            or str(support.mesh_type or "").lower() == "plane"
        ):
            support.visible = False
            support.params["hidden"] = True
            support.params["ghost"] = False
            support.params["opacity"] = 0.0

    document.mutate_sequence()
    ids = [node.feature_id for node in draft_nodes]
    closed_count = sum(1 for node in draft_nodes if node.parameters.get("profile_eligible"))
    return sketch_part, ids, closed_count


def cancel_sketch_session(document, session_id: str):
    """Remove the complete provisional sketch part and its Draft DAG children."""
    sketch_part = _find_sketch_session(document, session_id)
    if sketch_part is None:
        return False
    return document.delete_part(sketch_part.part_id)


def commit_sketch_to_document(document, entities, plane, sketch_name: str = "Sketch"):
    """Persist a planar sketch and every drawn entity as a real feature-DAG child.

    This is the single server-side commit path used by Finish Sketch and Save
    Sketch. It verifies the serialized document contains every created Draft
    Object before reporting success to the client.
    """
    entities = _normalize_sketch_entities(entities)
    vertices, indices, dimensions, plane_record = _sketch_part_geometry(entities, plane)
    sketch_part = document.add_part(
        name=str(sketch_name or "Sketch"),
        dimensions_mm=dimensions,
        volume_cm3=0.0,
        surface_area_cm2=0.0,
        mesh_type="sketch",
        params={
            "is_parametric_sketch": True,
            "sketch_entities_uv": [dict(entity) for entity in entities],
            "sketch_plane": plane_record,
            "color_hex": "#38bdf8",
            "opacity": 1.0,
        },
        position_mm=[0.0, 0.0, 0.0],
    )
    sketch_part.mesh_vertices = np.ascontiguousarray(vertices, dtype=np.float32)
    sketch_part.mesh_indices = np.ascontiguousarray(indices, dtype=np.uint32)
    draft_object_ids, closed_profile_count = register_draft_objects(sketch_part, entities, plane_record)

    serialized_features = document.to_dict()["parts"][sketch_part.part_id]["features"]
    serialized_ids = {str(feature.get("feature_id")) for feature in serialized_features}
    missing_ids = [feature_id for feature_id in draft_object_ids if feature_id not in serialized_ids]
    if missing_ids or len(draft_object_ids) != len(entities):
        document.parts.pop(sketch_part.part_id, None)
        raise SketchOperationError(
            f"Sketch DAG registration was incomplete ({len(draft_object_ids)}/{len(entities)} Draft Objects). Nothing was committed."
        )
    document.mutate_sequence()
    return sketch_part, draft_object_ids, closed_profile_count


def _draft_entities_for_part(sketch_part, selected_draft_object_ids=None, require_closed=True):
    """Resolve source entities from the exact committed Draft DAG nodes."""
    if not getattr(sketch_part, "params", {}).get("is_parametric_sketch"):
        raise SketchOperationError(f"{getattr(sketch_part, 'name', 'Selected item')} is not a committed parametric sketch.")
    nodes = [
        node for node in sketch_part.feature_dag.nodes.values()
        if node.feature_type.startswith("DRAFT_")
    ]
    requested = {str(value) for value in (selected_draft_object_ids or [])}
    if requested:
        matched = [node for node in nodes if node.feature_id in requested]
        if len(matched) != len(requested):
            raise SketchOperationError("One or more selected Draft Objects no longer exist in the selected sketch.")
    else:
        matched = nodes

    entities = []
    for node in matched:
        entity = dict(node.parameters.get("entity") or {})
        _path, closed = _entity_path(entity)
        if require_closed and not (closed and node.parameters.get("profile_eligible")):
            continue
        if not require_closed and closed:
            continue
        entities.append(entity)

    # Older saved sketches may not contain Draft DAG children. They may still be
    # read for migration, but the caller gets the same normalized entity rules.
    if not nodes and not requested:
        for entity in sketch_part.params.get("sketch_entities_uv") or []:
            _path, closed = _entity_path(entity)
            if (closed if require_closed else not closed):
                entities.append(dict(entity))
    return entities


def extrude_committed_sketch(sketch_part, distance_mm: float, selected_draft_object_ids=None):
    """Extrude all closed profiles, or only the explicitly selected Draft DAG nodes.

    A selected Draft Object is the smallest independently reusable sketch
    entity. This prevents selecting one circle in the DAG from accidentally
    extruding every other profile in the parent sketch.
    """
    requested = list(dict.fromkeys(str(value) for value in (selected_draft_object_ids or []) if value is not None))
    entities = _draft_entities_for_part(
        sketch_part,
        selected_draft_object_ids=requested or None,
        require_closed=True,
    )
    if requested and len(entities) != len(requested):
        raise SketchOperationError(
            "Extrude requires closed Draft Object profiles. Select a circle, rectangle, square or closed polygon in the DAG."
        )
    if not entities:
        raise SketchOperationError(
            "The selected sketch has no closed Draft Object profiles to extrude. Finish a circle, rectangle, square or closed polygon first."
        )
    plane = sketch_part.params.get("sketch_plane") or {}
    return extrude_sketch_profiles(entities, plane, distance_mm)


def _entity_wire(entity, plane, require_closed=True):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire
    from OCP.gp import gp_Pnt, gp_Ax2, gp_Dir, gp_Circ

    origin, normal, u_axis, v_axis = _plane_basis(plane)
    kind = _entity_kind(entity)
    path, closed = _entity_path(entity)
    if require_closed and not closed:
        raise SketchOperationError("Loft and Sweep profiles must be closed Draft Objects.")
    if not require_closed and closed:
        raise SketchOperationError("Sweep guide paths must be open lines or polylines.")

    if kind == "CIRCLE":
        if not require_closed:
            raise SketchOperationError("A circle cannot be used as an open sweep guide path.")
        center = _world(origin, u_axis, v_axis, [entity["u0"], entity["v0"]])
        radius = math.hypot(float(entity["u1"]) - float(entity["u0"]), float(entity["v1"]) - float(entity["v0"]))
        if radius < 0.1:
            raise SketchOperationError("Circle radius must be at least 0.1 mm.")
        circle = gp_Circ(gp_Ax2(gp_Pnt(*center.tolist()), gp_Dir(*normal.tolist()), gp_Dir(*u_axis.tolist())), radius)
        edge = BRepBuilderAPI_MakeEdge(circle)
        if not edge.IsDone():
            raise SketchOperationError("Could not construct a circular sketch profile.")
        wire = BRepBuilderAPI_MakeWire(edge.Edge())
        if not wire.IsDone():
            raise SketchOperationError("Could not construct a circular profile wire.")
        return wire.Wire()

    world_points = [_world(origin, u_axis, v_axis, uv) for uv in path]
    if require_closed:
        polygon = BRepBuilderAPI_MakePolygon()
        trimmed = world_points[:-1] if len(world_points) > 2 and np.linalg.norm(world_points[0] - world_points[-1]) < 1e-6 else world_points
        for point in trimmed:
            polygon.Add(gp_Pnt(*point.tolist()))
        polygon.Close()
        if not polygon.IsDone():
            raise SketchOperationError("Could not construct a closed wire from the Draft Object profile.")
        wire = polygon.Wire()
    else:
        if len(world_points) < 2:
            raise SketchOperationError("A sweep guide requires at least two points.")
        maker = BRepBuilderAPI_MakeWire()
        for start, end in zip(world_points[:-1], world_points[1:]):
            if np.linalg.norm(end - start) < 1e-6:
                continue
            edge = BRepBuilderAPI_MakeEdge(gp_Pnt(*start.tolist()), gp_Pnt(*end.tolist()))
            if not edge.IsDone():
                raise SketchOperationError("Could not construct one of the sweep guide edges.")
            maker.Add(edge.Edge())
        if not maker.IsDone():
            raise SketchOperationError("Sweep guide is disconnected or self-intersecting.")
        wire = maker.Wire()
    return wire


def loft_sketch_profiles(sketch_parts, solid=True, ruled=False, selected_draft_ids_by_sketch=None):
    """Create a true OpenCASCADE loft through one closed profile per sketch."""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    from OCP.BRepCheck import BRepCheck_Analyzer

    parts = list(sketch_parts or [])
    if len(parts) < 2:
        raise SketchOperationError("Loft requires at least two committed profile sketches. Select two or more Sketch Parts in the DAG.")
    selected_draft_ids_by_sketch = selected_draft_ids_by_sketch or {}
    maker = BRepOffsetAPI_ThruSections(bool(solid), bool(ruled), 1e-6)
    profile_count = 0
    for sketch_part in parts:
        ids = selected_draft_ids_by_sketch.get(sketch_part.part_id) or []
        entities = _draft_entities_for_part(sketch_part, ids, require_closed=True)
        if len(entities) != 1:
            raise SketchOperationError(
                f"Loft needs exactly one closed profile per section sketch; {sketch_part.name} has {len(entities)} eligible profile(s). Select one Draft Object or make a one-profile sketch."
            )
        wire = _entity_wire(entities[0], sketch_part.params.get("sketch_plane") or {}, require_closed=True)
        maker.AddWire(wire)
        profile_count += 1
    maker.Build()
    if not maker.IsDone():
        raise SketchOperationError("OpenCASCADE could not build the loft. Check section order, plane spacing and profile correspondence.")
    result = maker.Shape()
    if result is None or result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
        raise SketchOperationError("Loft produced an invalid B-Rep; no geometry was changed.")
    if solid and _shape_volume_for_sketch(result) <= 0:
        raise SketchOperationError("Loft did not produce a solid volume. Check that the section wires are closed and compatible.")
    return result, profile_count


def _shape_volume_for_sketch(shape):
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return float(props.Mass())


def sweep_sketch_profile(profile_sketch, path_sketch, twist_angle_deg=0.0, profile_draft_ids=None, path_draft_ids=None):
    """Sweep one closed sketch profile along one open line/polyline guide."""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipeShell
    from OCP.BRepCheck import BRepCheck_Analyzer

    twist = float(twist_angle_deg)
    if not math.isfinite(twist):
        raise SketchOperationError("Sweep twist angle must be a finite number.")
    if abs(twist) > 1e-6:
        raise SketchOperationError("Twisted sweep is not enabled in this build yet. Set Twist Angle to 0°; the non-twisted B-Rep sweep is fully supported.")

    profile_entities = _draft_entities_for_part(profile_sketch, profile_draft_ids, require_closed=True)
    path_entities = _draft_entities_for_part(path_sketch, path_draft_ids, require_closed=False)
    if len(profile_entities) != 1:
        raise SketchOperationError(f"Sweep requires exactly one closed profile; {profile_sketch.name} has {len(profile_entities)}.")
    if len(path_entities) != 1:
        raise SketchOperationError(f"Sweep requires exactly one open guide; {path_sketch.name} has {len(path_entities)}.")

    profile_wire = _entity_wire(profile_entities[0], profile_sketch.params.get("sketch_plane") or {}, require_closed=True)
    spine_wire = _entity_wire(path_entities[0], path_sketch.params.get("sketch_plane") or {}, require_closed=False)
    maker = BRepOffsetAPI_MakePipeShell(spine_wire)
    maker.SetMode(False)
    maker.Add(profile_wire, False, True)
    if not maker.IsReady():
        raise SketchOperationError("Sweep profile could not be positioned on the guide. Place the profile at the guide's start point and normal to its tangent.")
    maker.Build()
    if not maker.IsDone():
        raise SketchOperationError("OpenCASCADE could not build the sweep. Check guide continuity and profile placement.")
    if not maker.MakeSolid():
        raise SketchOperationError("Sweep could not close the swept shell into a solid. Check that the profile is closed.")
    result = maker.Shape()
    if result is None or result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
        raise SketchOperationError("Sweep produced an invalid B-Rep; no geometry was changed.")
    if _shape_volume_for_sketch(result) <= 0:
        raise SketchOperationError("Sweep produced no solid volume; no geometry was changed.")
    return result
