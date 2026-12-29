"""Small, testable joint-datum alignment helpers for GeoParametric3D.

Part display meshes are generated in document/world coordinates by
PartDefinition.generate_mesh().  Joint placement therefore updates the part's
XYZ Euler transform so that the *selected B datum point* lands on the selected
A datum point and the two selected datum normals become opposed (or parallel
when flipped).
"""
from __future__ import annotations

from math import atan2, cos, degrees, hypot, radians, sin, sqrt
from typing import Any, Iterable


def _vec3(value: Any, default: Iterable[float]) -> list[float]:
    if isinstance(value, dict):
        raw = [value.get("x", 0.0), value.get("y", 0.0), value.get("z", 0.0)]
    elif isinstance(value, (list, tuple)) and len(value) >= 3:
        raw = value[:3]
    else:
        raw = list(default)
    result = [float(v) for v in raw]
    if not all(abs(v) < float("inf") for v in result):
        raise ValueError("Joint datum contains a non-finite coordinate.")
    return result


def _normalize(value: Iterable[float], name: str) -> list[float]:
    vector = [float(v) for v in value]
    length = sqrt(sum(v * v for v in vector))
    if length < 1e-10:
        raise ValueError(f"{name} must be a non-zero vector.")
    return [v / length for v in vector]


def _rotation_xyz(rotation_deg: Iterable[float]):
    rx, ry, rz = [radians(float(v)) for v in rotation_deg]
    cx, sx = cos(rx), sin(rx)
    cy, sy = cos(ry), sin(ry)
    cz, sz = cos(rz), sin(rz)
    # Same composition used by document._apply_part_transform: Rz @ Ry @ Rx.
    return [
        [cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
        [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
        [-sy, cy * sx, cy * cx],
    ]


def _mat_vec(matrix, vector):
    return [sum(matrix[r][c] * vector[c] for c in range(3)) for r in range(3)]


def _mat_mul(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(3)) for c in range(3)] for r in range(3)]


def _align_rotation(source: Iterable[float], target: Iterable[float]):
    """Return the shortest proper rotation mapping source onto target."""
    a = _normalize(source, "Part B datum normal")
    b = _normalize(target, "Target joint normal")
    v = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    s = sqrt(sum(x * x for x in v))
    c = max(-1.0, min(1.0, sum(a[i] * b[i] for i in range(3))))
    if s < 1e-10:
        if c > 0.0:
            return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        # Exactly opposite vectors: choose a deterministic perpendicular axis.
        seed = [1.0, 0.0, 0.0] if abs(a[0]) < 0.8 else [0.0, 1.0, 0.0]
        axis = _normalize([
            a[1] * seed[2] - a[2] * seed[1],
            a[2] * seed[0] - a[0] * seed[2],
            a[0] * seed[1] - a[1] * seed[0],
        ], "Alignment axis")
        return [[2.0 * axis[r] * axis[cidx] - (1.0 if r == cidx else 0.0) for cidx in range(3)] for r in range(3)]

    # Rodrigues' formula, with K formed from the unnormalised cross product.
    k = [[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]]
    k2 = _mat_mul(k, k)
    factor = (1.0 - c) / (s * s)
    return [[(1.0 if r == col else 0.0) + k[r][col] + factor * k2[r][col] for col in range(3)] for r in range(3)]


def _euler_from_rotation(matrix) -> list[float]:
    """Extract XYZ Euler angles for Rz @ Ry @ Rx (degrees)."""
    sy = max(-1.0, min(1.0, -matrix[2][0]))
    ry = atan2(sy, sqrt(max(0.0, 1.0 - sy * sy)))
    cy = cos(ry)
    if abs(cy) > 1e-8:
        rx = atan2(matrix[2][1], matrix[2][2])
        rz = atan2(matrix[1][0], matrix[0][0])
    else:
        rx = atan2(-matrix[1][2], matrix[1][1])
        rz = 0.0
    return [degrees(rx), degrees(ry), degrees(rz)]


def align_part_to_joint_datums(part, datum_a: dict, datum_b: dict, offset_mm: float = 0.0, flip: bool = False) -> dict:
    """Mutate ``part`` so its selected datum point/normal aligns with datum A.

    The selected A normal defines the joint axis.  By default the B normal is
    opposed to A; Flip makes them parallel.  The offset is applied from A along
    its normal, with the sign reversed when flipped.
    """
    if not isinstance(datum_a, dict) or not isinstance(datum_b, dict):
        raise ValueError("Both joint datums are required.")

    old_position = _vec3(getattr(part, "position_mm", None), [0.0, 0.0, 0.0])
    old_rotation = _vec3(getattr(part, "rotation_deg", None), [0.0, 0.0, 0.0])
    a_origin = _vec3(datum_a.get("origin"), old_position)
    b_origin = _vec3(datum_b.get("origin"), old_position)
    a_normal = _normalize(_vec3(datum_a.get("normal"), [0.0, 0.0, 1.0]), "Part A datum normal")
    b_normal = _normalize(_vec3(datum_b.get("normal"), [0.0, 0.0, 1.0]), "Part B datum normal")
    offset = float(offset_mm)
    if not abs(offset) < float("inf"):
        raise ValueError("Joint offset must be finite.")

    sign = -1.0 if flip else 1.0
    target_origin = [a_origin[i] + a_normal[i] * offset * sign for i in range(3)]
    target_normal = [a_normal[i] * (-sign) for i in range(3)]

    current_rotation = _rotation_xyz(old_rotation)
    delta_rotation = _align_rotation(b_normal, target_normal)
    new_rotation_matrix = _mat_mul(delta_rotation, current_rotation)

    # The B datum's current world offset from the part translation includes its
    # local geometry scale and current rotation. Rotate that offset with the part
    # and choose a translation that fixes the datum exactly at the target point.
    b_offset = [b_origin[i] - old_position[i] for i in range(3)]
    rotated_offset = _mat_vec(delta_rotation, b_offset)
    new_position = [target_origin[i] - rotated_offset[i] for i in range(3)]
    new_rotation = _euler_from_rotation(new_rotation_matrix)

    part.position_mm = new_position
    part.rotation_deg = new_rotation
    return {
        "position_mm": new_position,
        "rotation_deg": new_rotation,
        "anchor_mm": target_origin,
        "axis": a_normal,
        "target_normal": target_normal,
    }


def _axis_angle_matrix(axis: Iterable[float], angle_radians: float):
    """Build a right-handed world-axis rotation matrix."""
    x, y, z = _normalize(axis, "Joint drive axis")
    c, sn = cos(float(angle_radians)), sin(float(angle_radians))
    t = 1.0 - c
    return [
        [t*x*x+c, t*x*y-sn*z, t*x*z+sn*y],
        [t*x*y+sn*z, t*y*y+c, t*y*z-sn*x],
        [t*x*z-sn*y, t*y*z+sn*x, t*z*z+c],
    ]


def drive_part_at_joint_datum(part, joint: dict, drive_value: float) -> dict:
    """Apply a single joint coordinate relative to the committed base pose.

    Revolute/cylindrical/ball joints interpret the value as degrees. Slider and
    pin-slot joints interpret it as millimetres. The world joint axis and anchor
    are retained when JOINT_COMMIT is created. Rigid and planar joints do not
    have a scalar drive in this first implementation.
    """
    if not isinstance(joint, dict):
        raise ValueError("A committed joint definition is required.")
    value = float(drive_value)
    if not abs(value) < float("inf"):
        raise ValueError("Joint drive value must be finite.")

    joint_type = str(joint.get("joint_type") or "rigid").lower()
    base_position = _vec3(joint.get("base_position_mm"), getattr(part, "position_mm", [0, 0, 0]))
    base_rotation = _vec3(joint.get("base_rotation_deg"), getattr(part, "rotation_deg", [0, 0, 0]))
    axis = _normalize(_vec3(joint.get("axis") or (joint.get("datum_a") or {}).get("normal"), [0, 0, 1]), "Joint drive axis")
    anchor = _vec3(joint.get("anchor_mm") or (joint.get("datum_a") or {}).get("origin"), base_position)

    if joint_type in ("slider", "pin_slot"):
        position = [base_position[i] + axis[i] * value for i in range(3)]
        rotation = base_rotation
    elif joint_type in ("revolute", "cylindrical", "ball"):
        delta = _axis_angle_matrix(axis, radians(value))
        base_matrix = _rotation_xyz(base_rotation)
        new_matrix = _mat_mul(delta, base_matrix)
        relative = [base_position[i] - anchor[i] for i in range(3)]
        rotated_relative = _mat_vec(delta, relative)
        position = [anchor[i] + rotated_relative[i] for i in range(3)]
        rotation = _euler_from_rotation(new_matrix)
    else:
        return {"position_mm": list(getattr(part, "position_mm", base_position)),
                "rotation_deg": list(getattr(part, "rotation_deg", base_rotation)),
                "driven": False}

    part.position_mm = position
    part.rotation_deg = rotation
    return {"position_mm": position, "rotation_deg": rotation, "driven": True}
