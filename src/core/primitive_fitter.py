"""
Analytical surface primitive fitter for GeoParametric3D STEP exports.
Fits smooth, line-free Cylinders, Cones, and Spheres to connected triangle
patches using pure NumPy SVD / least-squares so OpenCASCADE can emit exact
analytical B-Rep surfaces instead of hundreds of flat facet strips.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np


def _orthonormal_basis(axis: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Returns (u, v, n) right-handed orthonormal basis with n aligned to axis."""
    n = np.asarray(axis, dtype=np.float64)
    n_len = float(np.linalg.norm(n))
    if n_len < 1e-12:
        n = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    else:
        n = n / n_len
    ref = np.array([1.0, 0.0, 0.0], dtype=np.float64) if abs(n[0]) < 0.85 else np.array([0.0, 1.0, 0.0], dtype=np.float64)
    u = np.cross(n, ref)
    u /= float(np.linalg.norm(u) or 1.0)
    v = np.cross(n, u)
    return u, v, n


def _fit_circle_2d(xy: np.ndarray) -> Optional[Tuple[float, float, float, float]]:
    """
    Algebraic Kasa circle fit in 2D.
    Returns (cx, cy, radius, rms_residual) or None if degenerate.
    """
    if len(xy) < 4:
        return None
    x = xy[:, 0]
    y = xy[:, 1]
    A = np.column_stack([2.0 * x, 2.0 * y, np.ones(len(x), dtype=np.float64)])
    b = x * x + y * y
    try:
        sol, _, _, _ = np.linalg.lstsq(A, b, rcond=None)
    except Exception:
        return None
    cx, cy, c0 = float(sol[0]), float(sol[1]), float(sol[2])
    r2 = c0 + cx * cx + cy * cy
    if not math.isfinite(r2) or r2 <= 1e-10:
        return None
    r = math.sqrt(r2)
    dists = np.hypot(x - cx, y - cy)
    rms = float(np.sqrt(np.mean((dists - r) ** 2)))
    return cx, cy, r, rms


def fit_sphere(pts: np.ndarray, normals: Optional[np.ndarray] = None, rel_tol: float = 0.015) -> Optional[Dict[str, Any]]:
    """
    Fits an analytical sphere (center, radius) to 3D points.
    Validates radial RMS error relative to radius and (if provided) normal alignment.
    """
    if len(pts) < 12:
        return None
    p = np.asarray(pts, dtype=np.float64)
    A = np.column_stack([2.0 * p[:, 0], 2.0 * p[:, 1], 2.0 * p[:, 2], np.ones(len(p), dtype=np.float64)])
    b = np.sum(p * p, axis=1)
    try:
        sol, _, _, _ = np.linalg.lstsq(A, b, rcond=None)
    except Exception:
        return None
    center = sol[:3]
    r2 = float(sol[3] + np.dot(center, center))
    if not math.isfinite(r2) or r2 <= 1e-8:
        return None
    radius = math.sqrt(r2)
    if radius < 1e-4 or radius > 1e6:
        return None
    radial = np.linalg.norm(p - center, axis=1)
    rms = float(np.sqrt(np.mean((radial - radius) ** 2)))
    if rms > max(1e-3, radius * rel_tol):
        return None
    # Reject flat patches masquerading as giant spheres
    span = float(np.max(np.ptp(p, axis=0)))
    if span < radius * 0.25:
        return None
    if normals is not None and len(normals) > 0:
        # Check vertex/face normals roughly point radially from center
        pc = p - center
        pc_norm = np.linalg.norm(pc, axis=1, keepdims=True)
        pc_norm[pc_norm < 1e-12] = 1.0
        unit_pc = pc / pc_norm
        if len(normals) == len(p):
            align = np.abs(np.sum(unit_pc * normals, axis=1))
            if float(np.mean(align)) < 0.92:
                return None
    return {
        "type": "sphere",
        "center": [float(center[0]), float(center[1]), float(center[2])],
        "radius": float(radius),
        "rms": rms,
    }


def fit_cylinder(pts: np.ndarray, face_normals: np.ndarray, rel_tol: float = 0.015) -> Optional[Dict[str, Any]]:
    """
    Fits an analytical cylinder using SVD on face normals to recover the cylinder axis,
    followed by 2D circle fitting in the plane perpendicular to the axis.
    """
    if len(pts) < 8 or len(face_normals) < 6:
        return None
    n_arr = np.asarray(face_normals, dtype=np.float64)
    n_norms = np.linalg.norm(n_arr, axis=1, keepdims=True)
    valid_n = (n_norms[:, 0] > 1e-8)
    n_arr = n_arr[valid_n] / n_norms[valid_n]
    if len(n_arr) < 6:
        return None

    # Normals of a cylinder lie in a plane perpendicular to the axis -> smallest singular vector is axis
    try:
        _, svals, vt = np.linalg.svd(n_arr, full_matrices=False)
    except Exception:
        return None
    if len(svals) < 3 or svals[2] > 0.18 * max(svals[0], 1e-9):
        return None

    axis = vt[2]
    u, v, ax = _orthonormal_basis(axis)

    p = np.asarray(pts, dtype=np.float64)
    x2 = p @ u
    y2 = p @ v
    z_ax = p @ ax
    circ = _fit_circle_2d(np.column_stack([x2, y2]))
    if circ is None:
        return None
    cx, cy, radius, rms = circ
    if radius < 1e-4 or radius > 1e6:
        return None
    if rms > max(1e-3, radius * rel_tol):
        return None

    z_min = float(np.min(z_ax))
    z_max = float(np.max(z_ax))
    height = z_max - z_min
    if height < 1e-4:
        return None

    # Verify angular coverage so flat strips aren't misclassified
    angles = np.arctan2(y2 - cy, x2 - cx)
    u_sorted = np.sort(angles)
    gaps = np.diff(np.concatenate([u_sorted, [u_sorted[0] + 2.0 * math.pi]]))
    max_gap = float(np.max(gaps))
    arc_span = 2.0 * math.pi - max_gap
    if arc_span < math.radians(25.0):
        return None

    # Determine u_min / u_max for partial vs full cylinder
    is_full = max_gap < math.radians(35.0)
    if is_full:
        u_min, u_max = 0.0, 2.0 * math.pi
    else:
        gap_idx = int(np.argmax(gaps))
        u_min = float(u_sorted[(gap_idx + 1) % len(u_sorted)])
        u_max = u_min + arc_span

    origin_3d = u * cx + v * cy + ax * z_min
    return {
        "type": "cylinder",
        "origin": [float(origin_3d[0]), float(origin_3d[1]), float(origin_3d[2])],
        "axis": [float(ax[0]), float(ax[1]), float(ax[2])],
        "x_dir": [float(u[0]), float(u[1]), float(u[2])],
        "radius": float(radius),
        "height": float(height),
        "u_min": float(u_min),
        "u_max": float(u_max),
        "is_full": bool(is_full),
        "rms": rms,
    }


def fit_cone(pts: np.ndarray, face_normals: np.ndarray, rel_tol: float = 0.02) -> Optional[Dict[str, Any]]:
    """
    Fits an analytical cone/frustum by estimating the axis from face normals
    and fitting radius as a linear function of axial coordinate z.
    """
    if len(pts) < 10 or len(face_normals) < 8:
        return None
    n_arr = np.asarray(face_normals, dtype=np.float64)
    n_norms = np.linalg.norm(n_arr, axis=1, keepdims=True)
    valid_n = n_norms[:, 0] > 1e-8
    n_arr = n_arr[valid_n] / n_norms[valid_n]
    if len(n_arr) < 8:
        return None

    # Center normals around their mean -> variations lie perpendicular to cone axis
    n_mean = np.mean(n_arr, axis=0)
    if float(np.linalg.norm(n_mean)) < 0.05:
        axis_cand = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        try:
            _, _, vt = np.linalg.svd(n_arr, full_matrices=False)
            axis_cand = vt[2]
        except Exception:
            return None
    else:
        axis_cand = n_mean / float(np.linalg.norm(n_mean))

    u, v, ax = _orthonormal_basis(axis_cand)
    p = np.asarray(pts, dtype=np.float64)
    x2 = p @ u
    y2 = p @ v
    z_ax = p @ ax

    # Estimate centerline using 2D circle fit on full point cloud projected to XY
    circ = _fit_circle_2d(np.column_stack([x2, y2]))
    if circ is None:
        return None
    cx, cy, _, _ = circ

    radii = np.hypot(x2 - cx, y2 - cy)
    z_span = float(np.max(z_ax) - np.min(z_ax))
    if z_span < 1e-4:
        return None

    # Linear fit: r(z) = slope * z + intercept
    A = np.column_stack([z_ax, np.ones(len(z_ax), dtype=np.float64)])
    try:
        sol, _, _, _ = np.linalg.lstsq(A, radii, rcond=None)
    except Exception:
        return None
    slope, intercept = float(sol[0]), float(sol[1])
    half_angle = math.atan(abs(slope))
    if half_angle < math.radians(2.0) or half_angle > math.radians(82.0):
        return None  # Near-cylinder or near-plane; handled by those fitters

    pred_r = slope * z_ax + intercept
    rms = float(np.sqrt(np.mean((radii - pred_r) ** 2)))
    mean_r = float(np.mean(radii))
    if mean_r < 1e-4 or rms > max(1e-3, mean_r * rel_tol):
        return None

    z_min = float(np.min(z_ax))
    z_max = float(np.max(z_ax))
    r_ref = float(slope * z_min + intercept)
    if r_ref < 0.0:
        # Flip axis so reference radius is positive
        ax = -ax
        u, v, ax = _orthonormal_basis(ax)
        z_ax = p @ ax
        z_min = float(np.min(z_ax))
        z_max = float(np.max(z_ax))
        r_ref = float(max(0.0, np.min(radii)))
        slope = abs(slope)

    origin_3d = u * cx + v * cy + ax * z_min
    slant_len = (z_max - z_min) / max(math.cos(half_angle), 1e-6)
    return {
        "type": "cone",
        "origin": [float(origin_3d[0]), float(origin_3d[1]), float(origin_3d[2])],
        "axis": [float(ax[0]), float(ax[1]), float(ax[2])],
        "x_dir": [float(u[0]), float(u[1]), float(u[2])],
        "ref_radius": float(max(0.0, r_ref)),
        "half_angle": float(half_angle),
        "slant_height": float(slant_len),
        "u_min": 0.0,
        "u_max": 2.0 * math.pi,
        "rms": rms,
    }


def detect_analytical_primitives(
    vertices: np.ndarray,
    triangles: np.ndarray,
    weld_tolerance: float = 1e-3,
    min_cluster_tris: int = 10,
    max_planar_tri_ratio: float = 0.02,
    progress_cb: Optional[Any] = None,
) -> Tuple[List[Dict[str, Any]], np.ndarray]:
    """
    Groups connected non-planar triangle patches and fits smooth analytical
    Cylinders, Cones, and Spheres to them.
    Returns (fitted_primitives, remaining_triangles).
    """
    def _report(stage: str, detail: str = "", pct: int = 0):
        if callable(progress_cb):
            try:
                progress_cb(stage, detail, int(max(0, min(100, pct))))
            except Exception:
                pass

    if len(vertices) == 0 or len(triangles) == 0:
        return [], triangles

    raw_pos = np.ascontiguousarray(vertices[:, 0:3], dtype=np.float32)
    tris_raw = np.ascontiguousarray(triangles, dtype=np.int64).reshape((-1, 3))

    inv_weld = 1.0 / max(weld_tolerance, 1e-6)
    quant_pos = np.round(raw_pos * inv_weld).astype(np.int64)
    _, unique_idx, inverse_map = np.unique(quant_pos, axis=0, return_index=True, return_inverse=True)
    weld_pos = raw_pos[unique_idx]
    tris = inverse_map[tris_raw]

    p0 = weld_pos[tris[:, 0]]
    p1 = weld_pos[tris[:, 1]]
    p2 = weld_pos[tris[:, 2]]
    cross = np.cross(p1 - p0, p2 - p0)
    areas = np.linalg.norm(cross, axis=1) * 0.5
    valid = areas > 1e-9
    tris_valid = tris[valid]
    tris_raw_valid = tris_raw[valid]
    if len(tris_valid) == 0:
        return [], triangles

    normals = cross[valid] / (2.0 * areas[valid, np.newaxis])

    # Build vertex -> triangle adjacency for smooth connected-component grouping
    v_to_tris: Dict[int, List[int]] = {}
    for ti in range(len(tris_valid)):
        for k in range(3):
            v_to_tris.setdefault(int(tris_valid[ti, k]), []).append(ti)

    visited = np.zeros(len(tris_valid), dtype=bool)
    primitives: List[Dict[str, Any]] = []
    consumed = np.zeros(len(tris_valid), dtype=bool)
    cos_smooth = math.cos(math.radians(32.0))

    n_total = len(tris_valid)
    _report("Detecting smooth primitives", f"Scanning {n_total:,} triangles for cylinders, cones & spheres", 10)

    for start in range(n_total):
        if visited[start]:
            continue
        # BFS flood fill across shared vertices with smooth dihedral angle
        stack = [start]
        visited[start] = True
        comp: List[int] = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            cn = normals[cur]
            for k in range(3):
                vid = int(tris_valid[cur, k])
                for nbr in v_to_tris.get(vid, ()):
                    if not visited[nbr]:
                        if float(np.dot(cn, normals[nbr])) >= cos_smooth:
                            visited[nbr] = True
                            stack.append(nbr)

        if len(comp) < min_cluster_tris:
            continue

        comp_idx = np.array(comp, dtype=np.int64)
        comp_tris = tris_valid[comp_idx]
        comp_normals = normals[comp_idx]
        uniq_verts = np.unique(comp_tris.ravel())
        comp_pts = weld_pos[uniq_verts]

        # Skip flat patches (handled by planar N-gon dissolver)
        mean_n = np.mean(comp_normals, axis=0)
        mean_len = float(np.linalg.norm(mean_n))
        if mean_len > 1e-6:
            dots = comp_normals @ (mean_n / mean_len)
            if float(np.min(dots)) > 1.0 - max_planar_tri_ratio:
                continue

        fit = fit_cylinder(comp_pts, comp_normals)
        if fit is None:
            fit = fit_cone(comp_pts, comp_normals)
        if fit is None:
            fit = fit_sphere(comp_pts)

        if fit is not None:
            fit["triangle_count"] = len(comp)
            primitives.append(fit)
            consumed[comp_idx] = True

    remaining = tris_raw_valid[~consumed]
    _report(
        "Primitive detection complete",
        f"Found {len(primitives):,} analytical surfaces ({int(np.sum(consumed)):,} tris replaced)",
        100,
    )
    return primitives, remaining
