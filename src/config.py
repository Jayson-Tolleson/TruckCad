"""
GeoParametric3D Workstation Configuration, Unit Constants, and UI Schemas.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from enum import Enum

# ============================================================
# CANONICAL UNIT CONSTANTS & CONVERSION FUNCTIONS
# ============================================================

CANONICAL_LENGTH_UNIT: str = "mm"
CANONICAL_VOLUME_UNIT: str = "cm3"

MM_PER_INCH: float = 25.4
MM_PER_FOOT: float = 304.8
CM3_PER_IN3: float = 16.387064


def mm_to_inches(val_mm: float) -> float:
    """Converts linear millimeters to inches via strict division by 25.4."""
    return float(val_mm) / 25.4


def mm_to_feet(val_mm: float) -> float:
    """Converts linear millimeters to feet via strict division by 304.8."""
    return float(val_mm) / 304.8


def inches_to_mm(val_in: float) -> float:
    """Converts linear inches to canonical millimeters."""
    return float(val_in) * 25.4


def feet_to_mm(val_ft: float) -> float:
    """Converts linear feet to canonical millimeters."""
    return float(val_ft) * 304.8


def cm3_to_in3(val_cm3: float) -> float:
    """Converts cubic centimeters to cubic inches via strict division by 16.387064."""
    return float(val_cm3) / 16.387064


def in3_to_cm3(val_in3: float) -> float:
    """Converts cubic inches to cubic centimeters."""
    return float(val_in3) * 16.387064


def format_dimensions_dual(dx_mm: float, dy_mm: float, dz_mm: float, volume_cm3: float = 0.0) -> Dict[str, Any]:
    """
    Generates authoritative dual-unit (metric mm and imperial in/ft) dimension records.
    """
    dx_in = mm_to_inches(dx_mm)
    dy_in = mm_to_inches(dy_mm)
    dz_in = mm_to_inches(dz_mm)

    dx_ft = mm_to_feet(dx_mm)
    dy_ft = mm_to_feet(dy_mm)
    dz_ft = mm_to_feet(dz_mm)

    vol_in3 = cm3_to_in3(volume_cm3) if volume_cm3 else 0.0

    formatted = (
        f"Dimensions: {dx_in:.3f} × {dy_in:.3f} × {dz_in:.3f} in "
        f"({dx_ft:.3f} × {dy_ft:.3f} × {dz_ft:.3f} ft) "
        f"[{dx_mm:.1f} × {dy_mm:.1f} × {dz_mm:.1f} mm]"
    )

    return {
        "formatted": formatted,
        "mm": [dx_mm, dy_mm, dz_mm],
        "inches": [dx_in, dy_in, dz_in],
        "feet": [dx_ft, dy_ft, dz_ft],
        "volume_cm3": volume_cm3,
        "volume_in3": vol_in3,
    }


# ============================================================
# BINARY STREAMING CONFIGURATION
# ============================================================

@dataclass(frozen=True)
class StreamingConfig:
    magic_signature: bytes = b"XBF_STRM"
    header_size_bytes: int = 64
    vertex_stride_bytes: int = 32
    schema_version: int = 0x00000008
    default_ws_port: int = 5000
    default_ws_path: str = "/ws/geometry"
    target_fps: int = 60
    frame_interval_seconds: float = 1.0 / 60.0
    backpressure_queue_size: int = 4
    max_vertex_buffer_bytes: int = 128 * 1024 * 1024  # 128 MB


STREAMING_CONFIG = StreamingConfig()


# ============================================================
# GIZMO & MANIPULATOR CONFIGURATION
# ============================================================

class GizmoMode(str, Enum):
    SELECT = "select"
    TRANSLATE = "translate"
    ROTATE = "rotate"
    SCALE = "scale"
    MEASURE = "measure"


class CoordinateSpace(str, Enum):
    WORLD = "world"
    LOCAL = "local"
    VIEW = "view"


@dataclass
class GizmoConfig:
    mode: GizmoMode = GizmoMode.TRANSLATE
    space: CoordinateSpace = CoordinateSpace.WORLD
    size_pixels: int = 120
    snap_linear_enabled: bool = False
    snap_linear_increment_mm: float = 1.0
    snap_angular_enabled: bool = False
    snap_angular_increment_deg: float = 15.0
    axis_colors: Dict[str, str] = field(default_factory=lambda: {
        "x": "#ff3b30",
        "y": "#34c759",
        "z": "#007aff",
        "selection": "#ffcc00",
        "hover": "#ffffff",
    })


DEFAULT_GIZMO_CONFIG = GizmoConfig()


