"""
GeoParametric3D Authoritative CAD Document, B-Rep Topology, Parametric DAG,
Selection Architecture, and Transaction Journal.
Sections 2, 3, 4, 5, 6 of Technical Architectural Specification (paper.md).
"""

from __future__ import annotations
import copy
import abc
import hashlib
import time
import uuid
from dataclasses import dataclass, field
from enum import IntEnum, Enum
from typing import Dict, List, Any, Optional, Set, Tuple, Union
import numpy as np

from src.config import format_dimensions_dual, mm_to_inches, mm_to_feet, cm3_to_in3


class ShapeType(IntEnum):
    SOLID = 0
    SHELL = 1
    FACE = 2
    EDGE = 3
    VERTEX = 4
    COMPOUND = 5
    WIRE = 6


class SelectionFilter(str, Enum):
    FILTER_PART = "FILTER_PART"
    FILTER_FACE = "FILTER_FACE"
    FILTER_EDGE = "FILTER_EDGE"
    FILTER_VERTEX = "FILTER_VERTEX"


@dataclass
class DocumentMetadata:
    uuid: str = field(default_factory=lambda: str(uuid.uuid4()))
    schema_version: int = 8
    created_at: float = field(default_factory=time.time)
    modified_at: float = field(default_factory=time.time)
    title: str = "Untitled CAD Document"
    sequence_id: int = 0


@dataclass
class MetrologyUnits:
    canonical_unit: str = "mm"
    display_unit_linear: str = "in"
    display_unit_volume: str = "in3"
    precision_linear: int = 3
    precision_angular: int = 2


@dataclass
class MaterialProperties:
    material_id: str = "structural_steel"
    name: str = "Structural Steel ASTM A36"
    density_g_cm3: float = 7.85
    yield_strength_mpa: float = 250.0
    pbr_base_color: Tuple[float, float, float, float] = (0.2, 0.5, 0.9, 1.0)
    metallic: float = 0.8
    roughness: float = 0.3


@dataclass
class TopologyReference:
    entity_uid: str
    parent_part_id: str
    shape_type: ShapeType
    historical_ancestry: List[str] = field(default_factory=list)
    geometric_context: Dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def generate_uid(
        feature_uid: str,
        shape_type: ShapeType,
        generation_index: int,
        geometric_context: str = "",
    ) -> str:
        """
        Deterministic 64-bit Hex Hash persistent topological naming:
        EntityUID = Hash64(FeatureUID || SubShapeType || GenerationIndex || GeometricContext)
        """
        payload = f"{feature_uid}:{shape_type.value}:{generation_index}:{geometric_context}".encode("utf-8")
        return hashlib.sha256(payload).hexdigest()[:16]


@dataclass
class SelectionContext:
    active_filter: SelectionFilter = SelectionFilter.FILTER_PART
    selected_entity_uids: Set[str] = field(default_factory=set)
    highlight_color: str = "#ff9900"
    primary_selection: Optional[TopologyReference] = None

    def set_selection(self, entity: Optional[TopologyReference]) -> None:
        self.selected_entity_uids.clear()
        if entity:
            self.selected_entity_uids.add(entity.entity_uid)
            self.primary_selection = entity
        else:
            self.primary_selection = None

    def toggle_selection(self, entity: TopologyReference) -> bool:
        if entity.entity_uid in self.selected_entity_uids:
            self.selected_entity_uids.remove(entity.entity_uid)
            if self.primary_selection and self.primary_selection.entity_uid == entity.entity_uid:
                self.primary_selection = None
            return False
        else:
            self.selected_entity_uids.add(entity.entity_uid)
            self.primary_selection = entity
            return True

    def clear(self) -> None:
        self.selected_entity_uids.clear()
        self.primary_selection = None


@dataclass
class FeatureNode:
    feature_id: str
    name: str
    feature_type: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)
    is_dirty: bool = False
    evaluated_topology_uids: List[str] = field(default_factory=list)


class FeatureDAG:
    def __init__(self) -> None:
        self.nodes: Dict[str, FeatureNode] = {}
        self.execution_order: List[str] = []

    def add_feature(self, feature: FeatureNode) -> None:
        self.nodes[feature.feature_id] = feature
        self.invalidate_downstream(feature.feature_id)
        self._topological_sort()

    def mark_dirty(self, feature_id: str) -> None:
        if feature_id in self.nodes:
            self.nodes[feature_id].is_dirty = True
            self.invalidate_downstream(feature_id)

    def invalidate_downstream(self, feature_id: str) -> None:
        for fid, node in self.nodes.items():
            if feature_id in node.dependencies:
                node.is_dirty = True
                self.invalidate_downstream(fid)

    def _topological_sort(self) -> None:
        visited: Set[str] = set()
        order: List[str] = []

        def dfs(node_id: str) -> None:
            if node_id in visited:
                return
            visited.add(node_id)
            for dep in self.nodes.get(node_id, FeatureNode("", "", "")).dependencies:
                if dep in self.nodes:
                    dfs(dep)
            order.append(node_id)

        for nid in self.nodes:
            dfs(nid)
        self.execution_order = order


def _apply_part_transform(
    verts: np.ndarray,
    scale: List[float],
    rotation_deg: List[float],
    position_mm: List[float],
) -> np.ndarray:
    """Apply scale -> XYZ Euler rotation (deg) -> translation to an (N, 8) VBO (pos, normal, uv)."""
    sx, sy, sz = float(scale[0]), float(scale[1]), float(scale[2])
    verts[:, 0] *= sx
    verts[:, 1] *= sy
    verts[:, 2] *= sz

    rx_d, ry_d, rz_d = float(rotation_deg[0]), float(rotation_deg[1]), float(rotation_deg[2])
    if abs(rx_d) > 1e-6 or abs(ry_d) > 1e-6 or abs(rz_d) > 1e-6:
        rx, ry, rz = np.radians(rx_d), np.radians(ry_d), np.radians(rz_d)
        cx, sx_r = np.cos(rx), np.sin(rx)
        cy, sy_r = np.cos(ry), np.sin(ry)
        cz, sz_r = np.cos(rz), np.sin(rz)
        Rx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx_r], [0.0, sx_r, cx]], dtype=np.float32)
        Ry = np.array([[cy, 0.0, sy_r], [0.0, 1.0, 0.0], [-sy_r, 0.0, cy]], dtype=np.float32)
        Rz = np.array([[cz, -sz_r, 0.0], [sz_r, cz, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)
        R = Rz @ Ry @ Rx
        verts[:, 0:3] = verts[:, 0:3] @ R.T
        normals = verts[:, 3:6] @ R.T
        norms = np.linalg.norm(normals, axis=1, keepdims=True)
        norms = np.where(norms > 1e-8, norms, 1.0)
        verts[:, 3:6] = normals / norms

    px, py, pz = float(position_mm[0]), float(position_mm[1]), float(position_mm[2])
    verts[:, 0] += px
    verts[:, 1] += py
    verts[:, 2] += pz
    return verts


@dataclass
class PartDefinition:
    part_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = "1-Foot Reference Block"
    mesh_type: str = "box"
    position_mm: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    rotation_deg: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    scale: List[float] = field(default_factory=lambda: [1.0, 1.0, 1.0])
    dimensions_mm: Tuple[float, float, float] = (304.8, 304.8, 304.8)
    volume_cm3: float = 28316.846592
    surface_area_cm2: float = 5574.1824
    material: str = "Structural Steel"
    density_g_cm3: float = 7.85
    visible: bool = True
    params: Dict[str, Any] = field(default_factory=dict)
    # Optional authoritative mesh payload for imported geometry.
    mesh_vertices: Optional[np.ndarray] = None
    mesh_indices: Optional[np.ndarray] = None
    topology_map: Dict[str, TopologyReference] = field(default_factory=dict)
    feature_dag: FeatureDAG = field(default_factory=FeatureDAG)

    def get_dual_metrology(self) -> Dict[str, Any]:
        dx, dy, dz = self.dimensions_mm
        return format_dimensions_dual(dx, dy, dz, self.volume_cm3)

    def generate_mesh(self) -> Tuple[np.ndarray, np.ndarray]:
        """Return this part's mesh in document coordinates."""
        if self.mesh_vertices is not None and self.mesh_indices is not None:
            verts = np.ascontiguousarray(
                self.mesh_vertices, dtype=np.float32
            ).copy()
            indices = np.ascontiguousarray(
                self.mesh_indices, dtype=np.uint32
            ).reshape(-1).copy()

            if verts.ndim != 2 or verts.shape[1] != 8:
                raise ValueError(
                    f"Imported mesh vertices must have shape (N, 8); got {verts.shape}"
                )
            if len(indices) and int(indices.max()) >= len(verts):
                raise ValueError(
                    "Imported mesh contains an out-of-range vertex index"
                )
            is_wire = (
                self.mesh_type == "wireframe"
                or bool((self.params or {}).get("is_wireframe_only"))
                or bool((self.params or {}).get("is_cross_section"))
            )
            if is_wire:
                if len(indices) % 2:
                    raise ValueError(
                        "Wireframe line index count must be divisible by 2"
                    )
            elif len(indices) % 3:
                raise ValueError(
                    "Imported triangle index count must be divisible by 3"
                )
            verts = _apply_part_transform(verts, self.scale, self.rotation_deg, self.position_mm)
            return verts, indices

        from src.server.mesh_utils import (
            generate_box_vbo,
            generate_cylinder_vbo,
            generate_sphere_vbo,
            generate_cone_vbo,
            generate_torus_vbo,
            generate_prism_vbo,
            generate_wedge_vbo,
            generate_pyramid_vbo,
            generate_ellipsoid_vbo,
            generate_tube_vbo,
            generate_ellipse_vbo,
        )

        w, h, d = self.dimensions_mm
        mtype = self.mesh_type.lower()

        if mtype == "cylinder":
            r = self.params.get("radius_mm", max(w, d) / 2.0)
            ht = self.params.get("height_mm", h)
            verts, indices = generate_cylinder_vbo(r, ht)
        elif mtype == "sphere":
            r = self.params.get("radius_mm", max(w, h, d) / 2.0)
            verts, indices = generate_sphere_vbo(r)
        elif mtype == "cone":
            rb = self.params.get("bottom_radius_mm", max(w, d) / 2.0)
            rt = self.params.get("top_radius_mm", 0.0)
            ht = self.params.get("height_mm", h)
            verts, indices = generate_cone_vbo(rb, rt, ht)
        elif mtype == "torus":
            R = self.params.get("major_radius_mm", 120.0)
            r = self.params.get("minor_radius_mm", 30.0)
            verts, indices = generate_torus_vbo(R, r)
        elif mtype == "prism":
            n = int(self.params.get("sides", 6))
            r = self.params.get("radius_mm", max(w, d) / 2.0)
            ht = self.params.get("height_mm", h)
            verts, indices = generate_prism_vbo(n, r, ht)
        elif mtype == "wedge":
            wx = float(self.params.get("dx_mm", w))
            wy = float(self.params.get("dy_mm", h))
            wz = float(self.params.get("dz_mm", d))
            verts, indices = generate_wedge_vbo(wx, wy, wz)
        elif mtype == "pyramid":
            bs = float(self.params.get("base_size_mm", max(w, d)))
            ht = float(self.params.get("height_mm", h))
            verts, indices = generate_pyramid_vbo(bs, ht)
        elif mtype == "ellipsoid":
            rx = float(self.params.get("rx_mm", w / 2.0))
            ry = float(self.params.get("ry_mm", h / 2.0))
            rz = float(self.params.get("rz_mm", d / 2.0))
            verts, indices = generate_ellipsoid_vbo(rx, ry, rz)
        elif mtype == "tube":
            ro = float(self.params.get("outer_radius_mm", max(w, d) / 2.0))
            wt = float(self.params.get("wall_thickness_mm", max(2.0, ro * 0.15)))
            ln = float(self.params.get("length_mm", h))
            verts, indices = generate_tube_vbo(ro, wt, ln)
        elif mtype == "ellipse":
            a = float(self.params.get("semi_major_mm", w / 2.0))
            b = float(self.params.get("semi_minor_mm", d / 3.0))
            ht = float(self.params.get("height_mm", h * 0.4))
            verts, indices = generate_ellipse_vbo(a, b, ht)
        elif mtype == "plane":
            verts, indices = generate_box_vbo(400.0, 2.0, 400.0)
        else:
            verts, indices = generate_box_vbo(w, h, d)

        verts = np.ascontiguousarray(verts, dtype=np.float32).copy()
        indices = np.ascontiguousarray(indices, dtype=np.uint32).reshape(-1).copy()

        verts = _apply_part_transform(verts, self.scale, self.rotation_deg, self.position_mm)
        return verts, indices


@dataclass
class TransactionRecord:
    transaction_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    command_name: str = ""
    timestamp: float = field(default_factory=time.time)
    snapshot_before: Dict[str, Any] = field(default_factory=dict)
    snapshot_after: Dict[str, Any] = field(default_factory=dict)
    affected_entity_ids: List[str] = field(default_factory=list)


class TransactionJournal:
    def __init__(self, max_history: int = 50) -> None:
        self.undo_stack: List[TransactionRecord] = []
        self.redo_stack: List[TransactionRecord] = []
        self.max_history = max_history

    def record(self, txn: TransactionRecord) -> None:
        self.undo_stack.append(txn)
        if len(self.undo_stack) > self.max_history:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def undo(self) -> Optional[TransactionRecord]:
        if not self.undo_stack:
            return None
        txn = self.undo_stack.pop()
        self.redo_stack.append(txn)
        return txn

    def redo(self) -> Optional[TransactionRecord]:
        if not self.redo_stack:
            return None
        txn = self.redo_stack.pop()
        self.undo_stack.append(txn)
        return txn


class CADDocument:
    """
    Authoritative Server-Side CAD Document Root.
    Encapsulates lifecycle, B-Rep topology graph, parametric DAG, and transactions.
    """

    def __init__(self, title: str = "GeoParametric3D Document") -> None:
        self.metadata = DocumentMetadata(title=title)
        self.units = MetrologyUnits()
        self.materials = MaterialProperties()
        self.selection = SelectionContext()
        self.parts: Dict[str, PartDefinition] = {}
        self.journal = TransactionJournal()
        self._part_counter: int = 0
        self._init_default_scene()

    def _next_part_id(self) -> str:
        self._part_counter += 1
        return f"part_{self._part_counter:03d}"

    def _init_default_scene(self) -> None:
        # Default 1-Foot Canonical Reference Cube (304.8 x 304.8 x 304.8 mm)
        pid = self._next_part_id()
        part = PartDefinition(part_id=pid, name="1-Foot Reference Block", mesh_type="box")
        solid_uid = TopologyReference.generate_uid(pid, ShapeType.SOLID, 0, "root_box")
        part.topology_map[solid_uid] = TopologyReference(
            entity_uid=solid_uid,
            parent_part_id=part.part_id,
            shape_type=ShapeType.SOLID,
            historical_ancestry=[pid],
        )
        part.feature_dag.add_feature(FeatureNode(
            feature_id=f"feat_{pid}",
            name="1-Foot Reference Block",
            feature_type="PRIMITIVE_BOX",
            parameters={"width_mm": 304.8, "height_mm": 304.8, "depth_mm": 304.8}
        ))
        self.parts[part.part_id] = part
        self.selection.set_selection(part.topology_map[solid_uid])

    def add_part(self, name: str, dimensions_mm: Tuple[float, float, float] = (304.8, 304.8, 304.8), volume_cm3: float = 0.0, surface_area_cm2: float = 0.0, part_id: Optional[str] = None, mesh_type: str = "box", params: Optional[Dict[str, Any]] = None, position_mm: Optional[List[float]] = None) -> PartDefinition:
        pid = part_id or self._next_part_id()
        pos = position_mm if position_mm is not None else [0.0, 0.0, 0.0]
        part = PartDefinition(
            part_id=pid,
            name=name,
            mesh_type=mesh_type,
            position_mm=pos,
            dimensions_mm=dimensions_mm,
            volume_cm3=volume_cm3,
            surface_area_cm2=surface_area_cm2,
            params=params or {},
        )
        solid_uid = TopologyReference.generate_uid(pid, ShapeType.SOLID, 0, name)
        part.topology_map[solid_uid] = TopologyReference(
            entity_uid=solid_uid,
            parent_part_id=part.part_id,
            shape_type=ShapeType.SOLID,
            historical_ancestry=[pid],
        )
        feat_id = f"feat_{pid}"
        part.feature_dag.add_feature(FeatureNode(
            feature_id=feat_id,
            name=name,
            feature_type=f"PRIMITIVE_{mesh_type.upper()}",
            parameters=dict(part.params, dimensions_mm=list(dimensions_mm))
        ))
        self.parts[pid] = part
        self.selection.set_selection(part.topology_map[solid_uid])
        self.mutate_sequence()
        return part

    def duplicate_part(self, source_part_id: str, offset_mm: Optional[List[float]] = None) -> PartDefinition:
        """Create an independent document/DAG copy of an existing part.

        The copy retains its display mesh, physical metadata, transforms, and
        feature history, but receives fresh part, topology, and feature IDs.
        The default offset is zero; callers decide the placement policy.
        """
        source = self.parts.get(str(source_part_id))
        if source is None:
            raise KeyError(f"Cannot duplicate missing part: {source_part_id}")

        offset = list(offset_mm or (50.0, 0.0, 0.0))
        if len(offset) != 3:
            raise ValueError("Part duplication offset must contain exactly three values")
        offset = [float(value) for value in offset]
        if not all(np.isfinite(value) for value in offset):
            raise ValueError("Part duplication offset must contain finite values")

        new_part_id = self._next_part_id()
        while new_part_id in self.parts:
            new_part_id = self._next_part_id()

        duplicated = copy.deepcopy(source)
        duplicated.part_id = new_part_id
        duplicated.name = f"{source.name} Copy"
        duplicated.position_mm = [
            float(source.position_mm[i]) + offset[i] for i in range(3)
        ]
        duplicated.params = copy.deepcopy(source.params or {})
        duplicated.params["duplicate_of_part_id"] = source.part_id

        # A copied object is a separate topology owner. Never reuse the source
        # entity UIDs, otherwise selecting the copy could mutate/select its
        # source through the authoritative document selection map.
        topology_uid_map: Dict[str, str] = {}
        new_topology: Dict[str, TopologyReference] = {}
        for index, (old_uid, old_ref) in enumerate(source.topology_map.items()):
            new_uid = TopologyReference.generate_uid(
                new_part_id,
                old_ref.shape_type,
                index,
                f"duplicate:{source.part_id}:{old_uid}",
            )
            topology_uid_map[old_uid] = new_uid
            new_topology[new_uid] = TopologyReference(
                entity_uid=new_uid,
                parent_part_id=new_part_id,
                shape_type=old_ref.shape_type,
                historical_ancestry=list(old_ref.historical_ancestry) + [source.part_id],
                geometric_context=copy.deepcopy(old_ref.geometric_context),
            )
        duplicated.topology_map = new_topology

        # Clone the existing feature history while rewriting internal feature
        # dependencies and topology outputs. Append one explicit FEATURE_COPY
        # node, so the duplicate is visible as a distinct operation in the DAG.
        source_dag = source.feature_dag
        feature_order = list(source_dag.execution_order or source_dag.nodes.keys())
        feature_id_map = {
            old_id: f"{old_id}_copy_{new_part_id}" for old_id in feature_order
        }
        duplicated_dag = FeatureDAG()
        for old_id in feature_order:
            old_node = source_dag.nodes.get(old_id)
            if old_node is None:
                continue
            new_node = copy.deepcopy(old_node)
            new_node.feature_id = feature_id_map[old_id]
            new_node.dependencies = [
                feature_id_map.get(dep, dep) for dep in old_node.dependencies
            ]
            new_node.evaluated_topology_uids = [
                topology_uid_map.get(uid, uid)
                for uid in old_node.evaluated_topology_uids
            ]
            duplicated_dag.nodes[new_node.feature_id] = new_node

        duplicated_dag._topological_sort()
        depended_on = {
            dep
            for node in duplicated_dag.nodes.values()
            for dep in node.dependencies
        }
        terminal_features = [
            feature_id
            for feature_id in duplicated_dag.execution_order
            if feature_id not in depended_on
        ]
        copy_feature_id = f"feat_copy_{new_part_id}"
        duplicated_dag.add_feature(FeatureNode(
            feature_id=copy_feature_id,
            name=f"{source.name} Copy",
            feature_type="FEATURE_COPY",
            parameters={
                "source_part_id": source.part_id,
                "offset_mm": list(offset),
                "independent_copy": True,
            },
            dependencies=terminal_features,
            evaluated_topology_uids=list(new_topology.keys()),
        ))
        duplicated.feature_dag = duplicated_dag

        self.parts[new_part_id] = duplicated
        root_solid = next(
            (ref for ref in duplicated.topology_map.values() if ref.shape_type == ShapeType.SOLID),
            next(iter(duplicated.topology_map.values()), None),
        )
        self.selection.set_selection(root_solid)
        self.mutate_sequence()
        return duplicated

    def get_combined_geometry(self) -> Tuple[np.ndarray, np.ndarray]:
        """Generates contiguous unified VBO and index buffer for all visible parts in the scene."""
        all_verts = []
        all_indices = []
        vertex_offset = 0

        for part in self.parts.values():
            if not part.visible:
                continue
            if part.mesh_type == "wireframe" or (part.params or {}).get("is_wireframe_only"):
                continue
            v, idx = part.generate_mesh()
            if len(v) == 0:
                continue
            all_verts.append(v)
            if len(idx) > 0:
                all_indices.append(idx + vertex_offset)
            vertex_offset += len(v)

        if not all_verts:
            return np.zeros((0, 8), dtype=np.float32), np.zeros(0, dtype=np.uint32)
        
        combined_v = np.vstack(all_verts).astype(np.float32)
        combined_idx = np.concatenate(all_indices).astype(np.uint32) if all_indices else np.zeros(0, dtype=np.uint32)
        return combined_v, combined_idx

    def delete_part(self, part_id: str) -> bool:
        if part_id in self.parts:
            del self.parts[part_id]
            if self.selection.primary_selection and self.selection.primary_selection.parent_part_id == part_id:
                self.selection.clear()
            elif part_id in self.selection.selected_entity_uids:
                self.selection.clear()
            self.mutate_sequence()
            return True
        return False

    def get_parts_geometry_manifest(self) -> Dict[str, Any]:
        """Returns independent serialized geometry payloads per persistent part_id."""
        manifest = {}
        for pid, part in self.parts.items():
            if not part.visible:
                continue
            v, idx = part.generate_mesh()
            manifest[pid] = {
                "part_id": pid,
                "vertices": v.tolist(),
                "indices": idx.tolist(),
                "vertex_count": len(v),
                "index_count": len(idx),
                "dimensions_mm": list(part.dimensions_mm),
                "position_mm": list(part.position_mm),
                "rotation_deg": list(part.rotation_deg),
                "scale": list(part.scale),
                "material": part.material,
                "density": part.density_g_cm3,
                "visible": part.visible,
                "mesh_type": part.mesh_type,
                "is_wireframe_only": (
                    part.mesh_type == "wireframe"
                    or bool((part.params or {}).get("is_wireframe_only"))
                    or bool((part.params or {}).get("is_cross_section"))
                ),
            }
        return manifest

    def mutate_sequence(self) -> int:
        self.metadata.sequence_id += 1
        self.metadata.modified_at = time.time()
        return self.metadata.sequence_id

    def get_active_part(self) -> Optional[PartDefinition]:
        if not self.parts:
            return None
        return next(iter(self.parts.values()))

    def to_dict(self) -> Dict[str, Any]:
        active_part = self.get_active_part()
        metrology = active_part.get_dual_metrology() if active_part else {}
        return {
            "uuid": self.metadata.uuid,
            "title": self.metadata.title,
            "sequence_id": self.metadata.sequence_id,
            "created_at": self.metadata.created_at,
            "modified_at": self.metadata.modified_at,
            "units": self.units.__dict__,
            "metrology": metrology,
            "selection": {
                "active_filter": self.selection.active_filter.value,
                "selected_uids": list(self.selection.selected_entity_uids),
                "primary": self.selection.primary_selection.entity_uid if self.selection.primary_selection else None,
            },
            "parts": {
                pid: {
                    "part_id": p.part_id,
                    "name": p.name,
                    "mesh_type": p.mesh_type,
                    "position_mm": list(p.position_mm),
                    "rotation_deg": list(p.rotation_deg),
                    "scale": list(p.scale),
                    "dimensions_mm": list(p.dimensions_mm),
                    "volume_cm3": p.volume_cm3,
                    "surface_area_cm2": p.surface_area_cm2,
                    "material": p.material,
                    "density": p.density_g_cm3,
                    "visible": p.visible,
                    "params": dict(p.params or {}),
                    "topology_count": len(p.topology_map),
                    "features": [
                        {
                            "feature_id": f.feature_id,
                            "name": f.name,
                            "type": f.feature_type,
                            "parameters": f.parameters
                        }
                        for f in p.feature_dag.nodes.values()
                    ]
                }
                for pid, p in self.parts.items()
            },
            "joints": list(getattr(self, "joints", [])),
            "undo_count": len(self.journal.undo_stack),
            "redo_count": len(self.journal.redo_stack),
        }

    def selection_state_dict(self) -> Dict[str, Any]:
        active_part = self.get_active_part()
        part_id = active_part.part_id if active_part else "part_001"
        if not self.selection.selected_entity_uids:
            return {
                "part_id": None,
                "sub_entity": None,
                "multi_select": False
            }
        sub_filter = self.selection.active_filter.value.replace("FILTER_", "")
        return {
            "part_id": part_id,
            "sub_entity": {
                "type": sub_filter,
                "index": 0,
                "coordinates": [0.0, 0.0, 0.0]
            },
            "multi_select": len(self.selection.selected_entity_uids) > 1
        }


class Command(abc.ABC):
    """Abstract base class for all transactional CAD operations."""
    command_id: str
    params: Dict[str, Any]

    def __init__(self, command_id: str, **params: Any) -> None:
        self.command_id = command_id
        self.params = params

    @abc.abstractmethod
    def validate(self, doc: CADDocument) -> bool:
        pass

    @abc.abstractmethod
    def execute(self, doc: CADDocument) -> TransactionRecord:
        pass

    @abc.abstractmethod
    def rollback(self, doc: CADDocument, record: TransactionRecord) -> None:
        pass


class CommandDispatcher:
    """Unified Invocation Engine routing validated mutations to CADDocument."""

    def __init__(self, document: CADDocument) -> None:
        self.document = document
        self._command_registry: Dict[str, Any] = {}

    def register_command(self, name: str, command_cls: Any) -> None:
        self._command_registry[name] = command_cls

    def dispatch(self, command_name: str, **params: Any) -> Dict[str, Any]:
        doc = self.document
        if command_name == "EDIT_UNDO":
            rec = doc.journal.undo()
            if rec:
                doc.mutate_sequence()
                return {"status": "success", "action": "undo", "restored_txn": rec.transaction_id}
            return {"status": "noop", "message": "Undo stack is empty"}

        if command_name == "EDIT_REDO":
            rec = doc.journal.redo()
            if rec:
                doc.mutate_sequence()
                return {"status": "success", "action": "redo", "restored_txn": rec.transaction_id}
            return {"status": "noop", "message": "Redo stack is empty"}

        # Create transaction record for state mutation
        txn = TransactionRecord(
            command_name=command_name,
            snapshot_before=doc.to_dict(),
            affected_entity_ids=list(doc.selection.selected_entity_uids),
        )

        # Handle standard primitive creation and transforms
        if command_name in ("EDIT_DELETE", "DELETE_PART", "PART_DELETE"):
            target_id = params.get("part_id")
            if target_id and target_id in doc.parts:
                doc.delete_part(target_id)
            elif doc.selection.selected_entity_uids:
                for uid in list(doc.selection.selected_entity_uids):
                    for pid, p in list(doc.parts.items()):
                        if uid in p.topology_map or uid == pid:
                            doc.delete_part(pid)
            txn.snapshot_after = doc.to_dict()
            doc.journal.record(txn)
            return {
                "status": "success",
                "action": "delete",
                "document": doc.to_dict(),
            }

        if command_name.startswith("PRIMITIVE_"):
            prim_type = command_name.replace("PRIMITIVE_", "").capitalize()
            size = float(params.get("size", params.get("width_mm", 304.8)))
            new_part = doc.add_part(name=f"Solid {prim_type}", dimensions_mm=(size, size, size), volume_cm3=(size / 10.0) ** 3)
            doc.mutate_sequence()
            txn.snapshot_after = doc.to_dict()
            doc.journal.record(txn)
            return {
                "status": "success",
                "command": command_name,
                "primitive": prim_type,
                "part_id": new_part.part_id,
                "dimensions_mm": new_part.dimensions_mm,
                "sequence_id": doc.metadata.sequence_id,
                "document": doc.to_dict(),
            }

        if command_name.startswith("SELECTION_FILTER_"):
            flt_name = command_name.replace("SELECTION_", "")
            try:
                doc.selection.active_filter = SelectionFilter(flt_name)
            except ValueError:
                pass
            return {"status": "success", "active_filter": doc.selection.active_filter.value}

        doc.mutate_sequence()
        txn.snapshot_after = doc.to_dict()
        doc.journal.record(txn)
        return {
            "status": "success",
            "command": command_name,
            "sequence_id": doc.metadata.sequence_id,
            "document": doc.to_dict(),
        }
