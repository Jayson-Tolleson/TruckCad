"""
GeoParametric3D 3D Arrow-Slider Gizmo Manipulator & Event Handlers.
Encapsulates interactive translation, rotation, and scaling delta calculations with snapping.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import List, Tuple, Dict, Any, Optional
from enum import Enum

from src.config import GizmoMode, CoordinateSpace, mm_to_inches, inches_to_mm


class GizmoAxis(str, Enum):
    X = "x"
    Y = "y"
    Z = "z"
    XY = "xy"
    XZ = "xz"
    YZ = "yz"
    ALL = "all"
    NONE = "none"


@dataclass
class GizmoState:
    mode: GizmoMode = GizmoMode.TRANSLATE
    space: CoordinateSpace = CoordinateSpace.WORLD
    active_axis: GizmoAxis = GizmoAxis.NONE
    is_dragging: bool = False
    position_mm: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    rotation_deg: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    scale: List[float] = field(default_factory=lambda: [1.0, 1.0, 1.0])
    snap_linear_mm: Optional[float] = 1.0
    snap_angular_deg: Optional[float] = 15.0
    snap_enabled: bool = False


@dataclass
class GizmoTransformEvent:
    entity_id: str
    mode: GizmoMode
    axis: GizmoAxis
    delta_translation_mm: Tuple[float, float, float]
    delta_rotation_deg: Tuple[float, float, float]
    delta_scale: Tuple[float, float, float]
    absolute_position_mm: Tuple[float, float, float]
    matrix_4x4: List[float]


class GizmoSliders:
    """
    Calculates 3D transform interactions, axis-constrained slider projections,
    and delta snapping in canonical millimeter coordinates.
    """

    def __init__(self, initial_position_mm: Optional[List[float]] = None) -> None:
        self.state = GizmoState(
            position_mm=list(initial_position_mm) if initial_position_mm else [0.0, 0.0, 0.0]
        )
        self._drag_start_pos_mm: List[float] = [0.0, 0.0, 0.0]
        self._drag_start_rot_deg: List[float] = [0.0, 0.0, 0.0]
        self._drag_start_scale: List[float] = [1.0, 1.0, 1.0]

    def set_mode(self, mode: GizmoMode) -> None:
        self.state.mode = mode
        self.state.active_axis = GizmoAxis.NONE
        self.state.is_dragging = False

    def set_position(self, x_mm: float, y_mm: float, z_mm: float) -> None:
        self.state.position_mm = [float(x_mm), float(y_mm), float(z_mm)]

    def set_rotation(self, rx_deg: float, ry_deg: float, rz_deg: float) -> None:
        self.state.rotation_deg = [float(rx_deg), float(ry_deg), float(rz_deg)]

    def set_scale(self, sx: float, sy: float, sz: float) -> None:
        self.state.scale = [float(sx), float(sy), float(sz)]

    def start_drag(self, axis: GizmoAxis) -> None:
        self.state.active_axis = axis
        self.state.is_dragging = True
        self._drag_start_pos_mm = list(self.state.position_mm)
        self._drag_start_rot_deg = list(self.state.rotation_deg)
        self._drag_start_scale = list(self.state.scale)

    def end_drag(self) -> None:
        self.state.is_dragging = False
        self.state.active_axis = GizmoAxis.NONE

    def apply_translation_delta(
        self, entity_id: str, dx_mm: float, dy_mm: float, dz_mm: float
    ) -> GizmoTransformEvent:
        """
        Applies translation delta along active gizmo constraint axis with optional snapping.
        """
        axis = self.state.active_axis
        
        # Constrain to axis
        if axis == GizmoAxis.X:
            dy_mm, dz_mm = 0.0, 0.0
        elif axis == GizmoAxis.Y:
            dx_mm, dz_mm = 0.0, 0.0
        elif axis == GizmoAxis.Z:
            dx_mm, dy_mm = 0.0, 0.0
        elif axis == GizmoAxis.XY:
            dz_mm = 0.0
        elif axis == GizmoAxis.XZ:
            dy_mm = 0.0
        elif axis == GizmoAxis.YZ:
            dx_mm = 0.0

        # Apply linear snap if active
        if self.state.snap_enabled and self.state.snap_linear_mm and self.state.snap_linear_mm > 0:
            snap = self.state.snap_linear_mm
            dx_mm = round(dx_mm / snap) * snap
            dy_mm = round(dy_mm / snap) * snap
            dz_mm = round(dz_mm / snap) * snap

        self.state.position_mm[0] += dx_mm
        self.state.position_mm[1] += dy_mm
        self.state.position_mm[2] += dz_mm

        mat = self._compute_transform_matrix()
        return GizmoTransformEvent(
            entity_id=entity_id,
            mode=GizmoMode.TRANSLATE,
            axis=axis,
            delta_translation_mm=(dx_mm, dy_mm, dz_mm),
            delta_rotation_deg=(0.0, 0.0, 0.0),
            delta_scale=(0.0, 0.0, 0.0),
            absolute_position_mm=tuple(self.state.position_mm),
            matrix_4x4=mat,
        )

    def apply_rotation_delta(
        self, entity_id: str, drx_deg: float, dry_deg: float, drz_deg: float
    ) -> GizmoTransformEvent:
        """
        Applies rotation delta around active axis with optional angular snapping.
        """
        axis = self.state.active_axis

        if axis == GizmoAxis.X:
            dry_deg, drz_deg = 0.0, 0.0
        elif axis == GizmoAxis.Y:
            drx_deg, drz_deg = 0.0, 0.0
        elif axis == GizmoAxis.Z:
            drx_deg, dry_deg = 0.0, 0.0

        if self.state.snap_enabled and self.state.snap_angular_deg and self.state.snap_angular_deg > 0:
            snap = self.state.snap_angular_deg
            drx_deg = round(drx_deg / snap) * snap
            dry_deg = round(dry_deg / snap) * snap
            drz_deg = round(drz_deg / snap) * snap

        self.state.rotation_deg[0] = (self.state.rotation_deg[0] + drx_deg) % 360.0
        self.state.rotation_deg[1] = (self.state.rotation_deg[1] + dry_deg) % 360.0
        self.state.rotation_deg[2] = (self.state.rotation_deg[2] + drz_deg) % 360.0

        mat = self._compute_transform_matrix()
        return GizmoTransformEvent(
            entity_id=entity_id,
            mode=GizmoMode.ROTATE,
            axis=axis,
            delta_translation_mm=(0.0, 0.0, 0.0),
            delta_rotation_deg=(drx_deg, dry_deg, drz_deg),
            delta_scale=(0.0, 0.0, 0.0),
            absolute_position_mm=tuple(self.state.position_mm),
            matrix_4x4=mat,
        )

    def _compute_transform_matrix(self) -> List[float]:
        """
        Computes standard column-major 4x4 affine transform matrix [Float32 x 16].
        """
        tx, ty, tz = self.state.position_mm
        rx = math.radians(self.state.rotation_deg[0])
        ry = math.radians(self.state.rotation_deg[1])
        rz = math.radians(self.state.rotation_deg[2])
        sx, sy, sz = self.state.scale

        cx, sx_s = math.cos(rx), math.sin(rx)
        cy, sy_s = math.cos(ry), math.sin(ry)
        cz, sz_s = math.cos(rz), math.sin(rz)

        # Rotation matrix R = Rz * Ry * Rx
        r00 = (cy * cz) * sx
        r01 = (cy * sz_s) * sx
        r02 = (-sy_s) * sx

        r10 = (sx_s * sy_s * cz - cx * sz_s) * sy
        r11 = (sx_s * sy_s * sz_s + cx * cz) * sy
        r12 = (sx_s * cy) * sy

        r20 = (cx * sy_s * cz + sx_s * sz_s) * sz
        r21 = (cx * sy_s * sz_s - sx_s * cz) * sz
        r22 = (cx * cy) * sz

        # Column-major 4x4 format suitable for WebGL
        return [
            r00, r01, r02, 0.0,
            r10, r11, r12, 0.0,
            r20, r21, r22, 0.0,
            tx,  ty,  tz,  1.0,
        ]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.state.mode.value,
            "space": self.state.space.value,
            "active_axis": self.state.active_axis.value,
            "is_dragging": self.state.is_dragging,
            "position_mm": self.state.position_mm,
            "rotation_deg": self.state.rotation_deg,
            "scale": self.state.scale,
            "snap_enabled": self.state.snap_enabled,
            "matrix_4x4": self._compute_transform_matrix(),
        }
