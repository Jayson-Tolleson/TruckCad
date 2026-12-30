"""
GeoParametric3D Multi-Topology Selection & CSnap Engine.
Implements hierarchical raycast arbitration (Vertex -> Edge -> Face -> Part),
Möller-Trumbore ray-triangle intersection over 32-byte interleaved VBOs,
edge-distance tests, face centroids, and CSnap feature/grid projection.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple, Any, Set
import numpy as np


class SelectionMode(str, Enum):
    PART = "PART"
    FACE = "FACE"
    EDGE = "EDGE"
    LINE = "EDGE"
    VERTEX = "VERTEX"


class SnapTargetType(str, Enum):
    NONE = "NONE"
    GRID = "GRID"
    VERTEX = "VERTEX"
    EDGE_MIDPOINT = "EDGE_MIDPOINT"
    FACE_CENTER = "FACE_CENTER"
    AXIS_ALIGNMENT = "AXIS_ALIGNMENT"


@dataclass
class RaycastHit:
    hit: bool = False
    distance: float = float("inf")
    point_world: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    normal_world: Tuple[float, float, float] = (0.0, 0.0, 1.0)
    entity_id: str = ""
    sub_entity_id: str = ""
    sub_index: int = -1
    face_id: int = -1
    primitive_type: str = "part"
    selection_mode: SelectionMode = SelectionMode.PART
    edge_vertices: Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float]]] = None
    vertex_coord: Optional[Tuple[float, float, float]] = None
    face_centroid: Optional[Tuple[float, float, float]] = None
    face_triangles: Optional[List[int]] = None
    outer_wire_vertices: Optional[List[Tuple[float, float, float]]] = None


@dataclass
class SnapResult:
    snapped: bool = False
    position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    target_type: SnapTargetType = SnapTargetType.NONE
    entity_id: Optional[str] = None
    snap_normal: Tuple[float, float, float] = (0.0, 0.0, 1.0)
    distance_to_ray: float = 0.0


class CSnapHandler:
    """
    Coordinate and geometric feature snapping arbiter.
    Computes real-time snapping vectors for vertex endpoints, edge midpoints,
    face centroids, coordinate axes, and reference grid.
    """

    def __init__(self, grid_spacing_mm: float = 10.0, snap_radius_mm: float = 8.0):
        self.grid_spacing = float(grid_spacing_mm)
        self.snap_radius = float(snap_radius_mm)
        self.enabled = True

    def snap_to_grid(self, pt: Tuple[float, float, float]) -> Tuple[float, float, float]:
        gs = self.grid_spacing
        return (
            round(pt[0] / gs) * gs,
            round(pt[1] / gs) * gs,
            round(pt[2] / gs) * gs,
        )

    def evaluate_snap(
        self,
        ray_orig: np.ndarray,
        ray_dir: np.ndarray,
        vertices_stride8: np.ndarray,
        indices: Optional[np.ndarray] = None,
        snap_to_features: bool = True,
        snap_to_grid: bool = True,
    ) -> SnapResult:
        if not self.enabled:
            return SnapResult(False, (0.0, 0.0, 0.0), SnapTargetType.NONE)

        best_snap = SnapResult(False, (0.0, 0.0, 0.0), SnapTargetType.NONE)
        min_dist_to_ray = self.snap_radius

        # 1. Feature Snapping: Vertices & Edge Midpoints & Face Centroids
        if snap_to_features and len(vertices_stride8) > 0:
            pos = vertices_stride8[:, 0:3]

            # A. Vertex Endpoints Snap
            v_vec = pos - ray_orig
            proj = np.dot(v_vec, ray_dir)
            valid_mask = proj > 0
            if np.any(valid_mask):
                closest_pts = ray_orig + np.outer(proj, ray_dir)
                dists = np.linalg.norm(pos - closest_pts, axis=1)
                min_idx = np.argmin(dists)
                if dists[min_idx] < min_dist_to_ray:
                    min_dist_to_ray = dists[min_idx]
                    best_snap = SnapResult(
                        snapped=True,
                        position=tuple(float(c) for c in pos[min_idx]),
                        target_type=SnapTargetType.VERTEX,
                        distance_to_ray=float(dists[min_idx]),
                    )

            # B. Edge Midpoints & Face Centroids Snap
            tri_count = len(indices) // 3 if indices is not None else len(vertices_stride8) // 3
            for t in range(tri_count):
                if indices is not None:
                    i0, i1, i2 = indices[t * 3], indices[t * 3 + 1], indices[t * 3 + 2]
                else:
                    i0, i1, i2 = t * 3, t * 3 + 1, t * 3 + 2

                v0 = pos[i0]
                v1 = pos[i1]
                v2 = pos[i2]

                # Edge midpoints
                midpoints = [(v0 + v1) * 0.5, (v1 + v2) * 0.5, (v2 + v0) * 0.5]
                for mid in midpoints:
                    w = mid - ray_orig
                    pr = np.dot(w, ray_dir)
                    if pr > 0:
                        c_pt = ray_orig + pr * ray_dir
                        d = float(np.linalg.norm(mid - c_pt))
                        if d < min_dist_to_ray:
                            min_dist_to_ray = d
                            best_snap = SnapResult(
                                snapped=True,
                                position=tuple(float(c) for c in mid),
                                target_type=SnapTargetType.EDGE_MIDPOINT,
                                distance_to_ray=d,
                            )

                # Face centroid
                face_center = (v0 + v1 + v2) / 3.0
                w_fc = face_center - ray_orig
                pr_fc = np.dot(w_fc, ray_dir)
                if pr_fc > 0:
                    c_pt = ray_orig + pr_fc * ray_dir
                    d = float(np.linalg.norm(face_center - c_pt))
                    if d < min_dist_to_ray:
                        min_dist_to_ray = d
                        best_snap = SnapResult(
                            snapped=True,
                            position=tuple(float(c) for c in face_center),
                            target_type=SnapTargetType.FACE_CENTER,
                            distance_to_ray=d,
                        )

        if best_snap.snapped:
            return best_snap

        # 2. Reference Ground Plane / Grid Snapping (Z = 0)
        if snap_to_grid and abs(ray_dir[2]) > 1e-6:
            t = -ray_orig[2] / ray_dir[2]
            if t > 0:
                hit_pt = ray_orig + t * ray_dir
                snapped_grid = self.snap_to_grid(tuple(hit_pt))
                return SnapResult(
                    snapped=True,
                    position=snapped_grid,
                    target_type=SnapTargetType.GRID,
                    distance_to_ray=0.0,
                )

        return SnapResult(False, (0.0, 0.0, 0.0), SnapTargetType.NONE)


class SelectionEngine:
    """
    Hierarchical Multi-Topology Selection Arbiter and Analytical Raycaster.
    Prioritizes picking levels: Vertex -> Edge -> Face -> Part based on proximity thresholds.
    Supports stateful single/multi-selection, click-off background deselection, and hover tracking.
    """

    def __init__(self, default_part_id: str = "part_001"):
        self.default_part_id = default_part_id
        self.active_mode = SelectionMode.PART
        self.csnap = CSnapHandler()
        self.hovered_item: Optional[RaycastHit] = None
        self.selected_items: Dict[str, RaycastHit] = {}
        self.vertex_pick_radius_mm = 6.0
        self.edge_pick_radius_mm = 4.0
        self.multi_select_enabled = False

    def set_selection_mode(self, mode: SelectionMode) -> None:
        self.active_mode = mode

    def clear_selection(self) -> Dict[str, Any]:
        """Clears all currently selected entities (click-off background deselection)."""
        self.selected_items.clear()
        return self.get_selection_state()

    def get_selected_list(self) -> List[RaycastHit]:
        """Returns ordered list of all active selected hit targets."""
        return list(self.selected_items.values())

    def clear(self) -> Dict[str, Any]:
        self.hovered_item = None
        return self.clear_selection()

    def get_selection_state(self) -> Dict[str, Any]:
        """Formats selection payload per architectural spec schema."""
        if not self.selected_items:
            return {
                "part_id": None,
                "sub_entity": None,
                "selected_count": 0,
                "multi_select": self.multi_select_enabled,
            }
        first_hit = next(iter(self.selected_items.values()))
        sub_type = (
            first_hit.selection_mode.value
            if isinstance(first_hit.selection_mode, SelectionMode)
            else str(first_hit.selection_mode).upper()
        )
        return {
            "part_id": first_hit.entity_id or self.default_part_id,
            "sub_entity": {
                "type": sub_type,
                "index": first_hit.sub_index if first_hit.sub_index >= 0 else 0,
                "coordinates": list(first_hit.point_world),
            },
            "selected_count": len(self.selected_items),
            "multi_select": len(self.selected_items) > 1 or self.multi_select_enabled,
        }

    def set_hover(self, hit: Optional[RaycastHit]) -> None:
        """Updates current hover target without mutating persistent selections."""
        self.hovered_item = hit if (hit and hit.hit) else None

    def select_single(self, hit: Optional[RaycastHit]) -> Dict[str, Any]:
        """Selects a single hit target, or clears on null/miss (click-off deselection)."""
        self.selected_items.clear()
        if hit and hit.hit:
            key = f"{hit.entity_id}:{hit.sub_entity_id or hit.sub_index}"
            self.selected_items[key] = hit
        return self.get_selection_state()

    def toggle_selection(self, hit: Optional[RaycastHit]) -> Dict[str, Any]:
        """Toggles item selection for Shift/Ctrl multi-selection."""
        if not hit or not hit.hit:
            return self.get_selection_state()
        key = f"{hit.entity_id}:{hit.sub_entity_id or hit.sub_index}"
        if key in self.selected_items:
            del self.selected_items[key]
        else:
            self.selected_items[key] = hit
        return self.get_selection_state()

    def perform_hierarchical_raycast(
        self,
        ray_origin: Tuple[float, float, float],
        ray_direction: Tuple[float, float, float],
        vbo_stride8: np.ndarray,
        indices: Optional[np.ndarray] = None,
        entity_id: str = "1-Foot Reference Block",
    ) -> RaycastHit:
        """
        Evaluates ray against geometry using hierarchical picking priority:
        Vertex (closest proximity) -> Edge (nearest segment) -> Face (Möller-Trumbore) -> Part.
        """
        if len(vbo_stride8) == 0:
            return RaycastHit()

        orig = np.array(ray_origin, dtype=np.float32)
        direction = np.array(ray_direction, dtype=np.float32)
        norm_dir = np.linalg.norm(direction)
        if norm_dir > 1e-9:
            direction /= norm_dir

        pos = vbo_stride8[:, 0:3]
        tri_count = len(indices) // 3 if indices is not None else len(vbo_stride8) // 3

        # Broadphase AABB Slab check
        b_min = np.min(pos, axis=0)
        b_max = np.max(pos, axis=0)
        if not self._ray_aabb_intersect(orig, direction, b_min, b_max):
            return RaycastHit()

        # 1. VERTEX MODE OR HIERARCHICAL VERTEX PASS
        if self.active_mode in (SelectionMode.VERTEX, SelectionMode.PART):
            v_vec = pos - orig
            proj = np.dot(v_vec, direction)
            valid_mask = proj > 0
            if np.any(valid_mask):
                closest_pts = orig + np.outer(proj, direction)
                dists = np.linalg.norm(pos - closest_pts, axis=1)
                min_idx = np.argmin(dists)
                if dists[min_idx] <= self.vertex_pick_radius_mm:
                    v_coord = tuple(float(c) for c in pos[min_idx])
                    return RaycastHit(
                        hit=True,
                        distance=float(proj[min_idx]),
                        point_world=v_coord,
                        normal_world=tuple(float(c) for c in vbo_stride8[min_idx, 3:6]),
                        entity_id=entity_id,
                        sub_entity_id=f"vtx_{min_idx}",
                        sub_index=int(min_idx),
                        primitive_type="vertex",
                        selection_mode=SelectionMode.VERTEX if self.active_mode == SelectionMode.VERTEX else SelectionMode.PART,
                        vertex_coord=v_coord,
                    )

        # 2. EDGE MODE OR HIERARCHICAL EDGE PASS
        if self.active_mode in (SelectionMode.EDGE, SelectionMode.PART):
            closest_edge_dist = self.edge_pick_radius_mm
            best_edge_hit = None
            for t in range(tri_count):
                if indices is not None:
                    i0, i1, i2 = indices[t * 3], indices[t * 3 + 1], indices[t * 3 + 2]
                else:
                    i0, i1, i2 = t * 3, t * 3 + 1, t * 3 + 2

                edges = [(pos[i0], pos[i1]), (pos[i1], pos[i2]), (pos[i2], pos[i0])]
                for p0, p1 in edges:
                    d_ray, hit_p, t_ray = self._ray_to_segment_distance(orig, direction, p0, p1)
                    if d_ray < closest_edge_dist and t_ray > 0:
                        closest_edge_dist = d_ray
                        best_edge_hit = RaycastHit(
                            hit=True,
                            distance=float(t_ray),
                            point_world=tuple(float(c) for c in hit_p),
                            normal_world=(0.0, 0.0, 1.0),
                            entity_id=entity_id,
                            sub_entity_id=f"edge_{t}",
                            sub_index=int(t),
                            primitive_type="edge",
                            selection_mode=SelectionMode.EDGE if self.active_mode == SelectionMode.EDGE else SelectionMode.PART,
                            edge_vertices=(tuple(float(c) for c in p0), tuple(float(c) for c in p1)),
                        )
            if self.active_mode == SelectionMode.EDGE and best_edge_hit is not None:
                return best_edge_hit

        # 3. FACE / PART PASS: Möller-Trumbore Ray-Triangle Intersection
        closest_face_hit = RaycastHit()
        for t in range(tri_count):
            if indices is not None:
                i0, i1, i2 = indices[t * 3], indices[t * 3 + 1], indices[t * 3 + 2]
            else:
                i0, i1, i2 = t * 3, t * 3 + 1, t * 3 + 2

            v0 = pos[i0]
            v1 = pos[i1]
            v2 = pos[i2]

            dist = self._moller_trumbore(orig, direction, v0, v1, v2)
            if dist is not None and dist < closest_face_hit.distance:
                hit_pt = orig + dist * direction
                normal = vbo_stride8[i0, 3:6]
                face_c = (v0 + v1 + v2) / 3.0
                closest_face_hit = RaycastHit(
                    hit=True,
                    distance=float(dist),
                    point_world=tuple(float(c) for c in hit_pt),
                    normal_world=tuple(float(c) for c in normal),
                    entity_id=entity_id,
                    sub_entity_id=f"face_{t}",
                    sub_index=int(t),
                    primitive_type="face" if self.active_mode == SelectionMode.FACE else "part",
                    selection_mode=self.active_mode,
                    face_centroid=tuple(float(c) for c in face_c),
                )

        return closest_face_hit

    def perform_raycast(
        self,
        ray_origin: Tuple[float, float, float],
        ray_direction: Tuple[float, float, float],
        vbo_stride8: np.ndarray,
        indices: Optional[np.ndarray] = None,
        entity_id: str = "part_root",
    ) -> RaycastHit:
        return self.perform_hierarchical_raycast(ray_origin, ray_direction, vbo_stride8, indices, entity_id)

    @staticmethod
    def _ray_aabb_intersect(orig: np.ndarray, dir_vec: np.ndarray, b_min: np.ndarray, b_max: np.ndarray, margin: float = 10.0) -> bool:
        inv_dir = np.where(np.abs(dir_vec) > 1e-7, 1.0 / dir_vec, 1e7)
        t0 = (b_min - margin - orig) * inv_dir
        t1 = (b_max + margin - orig) * inv_dir
        tmin = np.minimum(t0, t1)
        tmax = np.maximum(t0, t1)
        enter = np.max(tmin)
        exit_val = np.min(tmax)
        return enter <= exit_val and exit_val >= 0

    @staticmethod
    def _moller_trumbore(orig: np.ndarray, dir_vec: np.ndarray, v0: np.ndarray, v1: np.ndarray, v2: np.ndarray) -> Optional[float]:
        eps = 1e-7
        edge1 = v1 - v0
        edge2 = v2 - v0
        pvec = np.cross(dir_vec, edge2)
        det = float(np.dot(edge1, pvec))
        if -eps < det < eps:
            return None
        inv_det = 1.0 / det
        tvec = orig - v0
        u = float(np.dot(tvec, pvec)) * inv_det
        if u < 0.0 or u > 1.0:
            return None
        qvec = np.cross(tvec, edge1)
        v = float(np.dot(dir_vec, qvec)) * inv_det
        if v < 0.0 or u + v > 1.0:
            return None
        t = float(np.dot(edge2, qvec)) * inv_det
        return float(t) if t > eps else None

    @staticmethod
    def _ray_to_segment_distance(
        r_orig: np.ndarray, r_dir: np.ndarray, s0: np.ndarray, s1: np.ndarray
    ) -> Tuple[float, np.ndarray, float]:
        u = s1 - s0
        v = r_dir
        w0 = s0 - r_orig
        a = float(np.dot(u, u))
        b = float(np.dot(u, v))
        c = float(np.dot(v, v))
        d = float(np.dot(u, w0))
        e = float(np.dot(v, w0))
        denom = a * c - b * b
        if abs(denom) < 1e-7:
            s = 0.0
            t = d / b if abs(b) > 1e-7 else 0.0
        else:
            s = (b * e - c * d) / denom
            t = (a * e - b * d) / denom
        s = max(0.0, min(1.0, s))
        pt_seg = s0 + s * u
        pt_ray = r_orig + t * v
        dist = float(np.linalg.norm(pt_seg - pt_ray))
        return dist, pt_seg, t
