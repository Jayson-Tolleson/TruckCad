"""
GeoParametric3D Procedural Mesh Generators & Geometry Synthesizers.
Produces 32-byte interleaved Float32Array vertex buffers [px, py, pz, nx, ny, nz, u, v]
and UInt32 index element buffers matching Section 2 and 3 of the Master Specification.
"""

from __future__ import annotations
import math
from typing import Tuple
import numpy as np


def generate_box_vbo(width: float = 304.8, height: float = 304.8, depth: float = 304.8) -> Tuple[np.ndarray, np.ndarray]:
    """
    Generates 24-vertex 36-index parametric box with explicit orthogonal normals.
    """
    w, h, d = float(width) / 2.0, float(height) / 2.0, float(depth) / 2.0

    # 24 vertices [Pos 3, Norm 3, UV 2] -> 8 floats = 32 bytes
    vertices = np.array([
        # Front (+Z)
        -w, -h,  d,  0.0,  0.0,  1.0,  0.0, 0.0,
         w, -h,  d,  0.0,  0.0,  1.0,  1.0, 0.0,
         w,  h,  d,  0.0,  0.0,  1.0,  1.0, 1.0,
        -w,  h,  d,  0.0,  0.0,  1.0,  0.0, 1.0,
        # Back (-Z)
         w, -h, -d,  0.0,  0.0, -1.0,  0.0, 0.0,
        -w, -h, -d,  0.0,  0.0, -1.0,  1.0, 0.0,
        -w,  h, -d,  0.0,  0.0, -1.0,  1.0, 1.0,
         w,  h, -d,  0.0,  0.0, -1.0,  0.0, 1.0,
        # Top (+Y)
        -w,  h,  d,  0.0,  1.0,  0.0,  0.0, 0.0,
         w,  h,  d,  0.0,  1.0,  0.0,  1.0, 0.0,
         w,  h, -d,  0.0,  1.0,  0.0,  1.0, 1.0,
        -w,  h, -d,  0.0,  1.0,  0.0,  0.0, 1.0,
        # Bottom (-Y)
        -w, -h, -d,  0.0, -1.0,  0.0,  0.0, 0.0,
         w, -h, -d,  0.0, -1.0,  0.0,  1.0, 0.0,
         w, -h,  d,  0.0, -1.0,  0.0,  1.0, 1.0,
        -w, -h,  d,  0.0, -1.0,  0.0,  0.0, 1.0,
        # Right (+X)
         w, -h,  d,  1.0,  0.0,  0.0,  0.0, 0.0,
         w, -h, -d,  1.0,  0.0,  0.0,  1.0, 0.0,
         w,  h, -d,  1.0,  0.0,  0.0,  1.0, 1.0,
         w,  h,  d,  1.0,  0.0,  0.0,  0.0, 1.0,
        # Left (-X)
        -w, -h, -d, -1.0,  0.0,  0.0,  0.0, 0.0,
        -w, -h,  d, -1.0,  0.0,  0.0,  1.0, 0.0,
        -w,  h,  d, -1.0,  0.0,  0.0,  1.0, 1.0,
        -w,  h, -d, -1.0,  0.0,  0.0,  0.0, 1.0,
    ], dtype=np.float32)

    indices = np.array([
         0,  1,  2,   0,  2,  3,  # Front
         4,  5,  6,   4,  6,  7,  # Back
         8,  9, 10,   8, 10, 11,  # Top
        12, 13, 14,  12, 14, 15,  # Bottom
        16, 17, 18,  16, 18, 19,  # Right
        20, 21, 22,  20, 22, 23   # Left
    ], dtype=np.uint32)

    return vertices.reshape((-1, 8)), indices


def generate_cylinder_vbo(radius: float = 100.0, height: float = 200.0, segments: int = 32) -> Tuple[np.ndarray, np.ndarray]:
    """
    Generates triangulated cylinder with side walls and end caps.
    """
    r, h = float(radius), float(height) / 2.0
    verts = []
    indices = []

    # Side wall
    base_idx = len(verts)
    for i in range(segments + 1):
        theta = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(theta), math.sin(theta)
        u = i / segments
        # Bottom vertex
        verts.append([r * ct, -h, r * st, ct, 0.0, st, u, 0.0])
        # Top vertex
        verts.append([r * ct,  h, r * st, ct, 0.0, st, u, 1.0])

    for i in range(segments):
        v0 = base_idx + i * 2
        v1 = v0 + 1
        v2 = v0 + 2
        v3 = v0 + 3
        indices.extend([v0, v2, v1, v1, v2, v3])

    # Top Cap (+Y)
    top_center_idx = len(verts)
    verts.append([0.0, h, 0.0, 0.0, 1.0, 0.0, 0.5, 0.5])
    top_start = len(verts)
    for i in range(segments + 1):
        theta = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(theta), math.sin(theta)
        verts.append([r * ct, h, r * st, 0.0, 1.0, 0.0, 0.5 + 0.5 * ct, 0.5 + 0.5 * st])

    for i in range(segments):
        indices.extend([top_center_idx, top_start + i, top_start + i + 1])

    # Bottom Cap (-Y)
    bot_center_idx = len(verts)
    verts.append([0.0, -h, 0.0, 0.0, -1.0, 0.0, 0.5, 0.5])
    bot_start = len(verts)
    for i in range(segments + 1):
        theta = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(theta), math.sin(theta)
        verts.append([r * ct, -h, r * st, 0.0, -1.0, 0.0, 0.5 + 0.5 * ct, 0.5 + 0.5 * st])

    for i in range(segments):
        indices.extend([bot_center_idx, bot_start + i + 1, bot_start + i])

    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def generate_sphere_vbo(radius: float = 120.0, u_segs: int = 24, v_segs: int = 16) -> Tuple[np.ndarray, np.ndarray]:
    """
    Generates UV sphere mesh with outward unit normals.
    """
    r = float(radius)
    verts = []
    indices = []

    for lat in range(v_segs + 1):
        theta = lat * math.pi / v_segs
        sin_theta, cos_theta = math.sin(theta), math.cos(theta)
        v = lat / v_segs

        for lon in range(u_segs + 1):
            phi = lon * 2.0 * math.pi / u_segs
            sin_phi, cos_phi = math.sin(phi), math.cos(phi)
            u = lon / u_segs

            nx = sin_theta * cos_phi
            ny = cos_theta
            nz = sin_theta * sin_phi
            verts.append([r * nx, r * ny, r * nz, nx, ny, nz, u, v])

    for lat in range(v_segs):
        for lon in range(u_segs):
            first = (lat * (u_segs + 1)) + lon
            second = first + u_segs + 1
            indices.extend([first, second, first + 1])
            indices.extend([second, second + 1, first + 1])

    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def generate_cone_vbo(bottom_radius: float = 100.0, top_radius: float = 0.0, height: float = 150.0, segments: int = 32) -> Tuple[np.ndarray, np.ndarray]:
    """
    Generates conical frustum / truncated cone mesh.
    """
    rb, rt, h = float(bottom_radius), float(top_radius), float(height) / 2.0
    verts = []
    indices = []

    # Side wall
    slant = math.atan2(rb - rt, 2.0 * h)
    cos_slant, sin_slant = math.cos(slant), math.sin(slant)
    base_idx = len(verts)

    for i in range(segments + 1):
        theta = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(theta), math.sin(theta)
        u = i / segments
        nx, ny, nz = ct * cos_slant, sin_slant, st * cos_slant
        verts.append([rb * ct, -h, rb * st, nx, ny, nz, u, 0.0])
        verts.append([rt * ct,  h, rt * st, nx, ny, nz, u, 1.0])

    for i in range(segments):
        v0 = base_idx + i * 2
        v1 = v0 + 1
        v2 = v0 + 2
        v3 = v0 + 3
        indices.extend([v0, v2, v1, v1, v2, v3])

    # Bottom Cap
    bot_center = len(verts)
    verts.append([0.0, -h, 0.0, 0.0, -1.0, 0.0, 0.5, 0.5])
    bot_start = len(verts)
    for i in range(segments + 1):
        theta = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(theta), math.sin(theta)
        verts.append([rb * ct, -h, rb * st, 0.0, -1.0, 0.0, 0.5 + 0.5 * ct, 0.5 + 0.5 * st])
    for i in range(segments):
        indices.extend([bot_center, bot_start + i + 1, bot_start + i])

    # Top Cap (if non-zero radius)
    if rt > 0.0:
        top_center = len(verts)
        verts.append([0.0, h, 0.0, 0.0, 1.0, 0.0, 0.5, 0.5])
        top_start = len(verts)
        for i in range(segments + 1):
            theta = 2.0 * math.pi * (i / segments)
            ct, st = math.cos(theta), math.sin(theta)
            verts.append([rt * ct, h, rt * st, 0.0, 1.0, 0.0, 0.5 + 0.5 * ct, 0.5 + 0.5 * st])
        for i in range(segments):
            indices.extend([top_center, top_start + i, top_start + i + 1])

    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def generate_torus_vbo(major_radius: float = 120.0, minor_radius: float = 30.0, u_segs: int = 24, v_segs: int = 16) -> Tuple[np.ndarray, np.ndarray]:
    """
    Generates 3D parametric torus mesh.
    """
    R, r = float(major_radius), float(minor_radius)
    verts = []
    indices = []

    for u_idx in range(u_segs + 1):
        u = u_idx * 2.0 * math.pi / u_segs
        cu, su = math.cos(u), math.sin(u)
        u_coord = u_idx / u_segs

        for v_idx in range(v_segs + 1):
            v = v_idx * 2.0 * math.pi / v_segs
            cv, sv = math.cos(v), math.sin(v)
            v_coord = v_idx / v_segs

            px = (R + r * cv) * cu
            py = r * sv
            pz = (R + r * cv) * su

            nx = cv * cu
            ny = sv
            nz = cv * su

            verts.append([px, py, pz, nx, ny, nz, u_coord, v_coord])

    for u_idx in range(u_segs):
        for v_idx in range(v_segs):
            first = (u_idx * (v_segs + 1)) + v_idx
            second = first + v_segs + 1
            indices.extend([first, second, first + 1])
            indices.extend([second, second + 1, first + 1])

    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def generate_prism_vbo(sides: int = 6, radius: float = 80.0, height: float = 150.0) -> Tuple[np.ndarray, np.ndarray]:
    """
    Generates regular N-gonal prism mesh.
    """
    n, r, h = max(3, int(sides)), float(radius), float(height) / 2.0
    verts = []
    indices = []

    # Side faces
    base_idx = len(verts)
    for i in range(n + 1):
        theta = 2.0 * math.pi * (i / n)
        ct, st = math.cos(theta), math.sin(theta)
        u = i / n
        verts.append([r * ct, -h, r * st, ct, 0.0, st, u, 0.0])
        verts.append([r * ct,  h, r * st, ct, 0.0, st, u, 1.0])

    for i in range(n):
        v0 = base_idx + i * 2
        v1 = v0 + 1
        v2 = v0 + 2
        v3 = v0 + 3
        indices.extend([v0, v2, v1, v1, v2, v3])

    # Top cap
    top_c = len(verts)
    verts.append([0.0, h, 0.0, 0.0, 1.0, 0.0, 0.5, 0.5])
    top_s = len(verts)
    for i in range(n + 1):
        theta = 2.0 * math.pi * (i / n)
        verts.append([r * math.cos(theta), h, r * math.sin(theta), 0.0, 1.0, 0.0, 0.5, 0.5])
    for i in range(n):
        indices.extend([top_c, top_s + i, top_s + i + 1])

    # Bottom cap
    bot_c = len(verts)
    verts.append([0.0, -h, 0.0, 0.0, -1.0, 0.0, 0.5, 0.5])
    bot_s = len(verts)
    for i in range(n + 1):
        theta = 2.0 * math.pi * (i / n)
        verts.append([r * math.cos(theta), -h, r * math.sin(theta), 0.0, -1.0, 0.0, 0.5, 0.5])
    for i in range(n):
        indices.extend([bot_c, bot_s + i + 1, bot_s + i])

    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def generate_wedge_vbo(dx: float = 200.0, dy: float = 100.0, dz: float = 80.0) -> Tuple[np.ndarray, np.ndarray]:
    """
    Generates angular ramp / wedge primitive mesh.
    """
    x, y, z = float(dx) / 2.0, float(dy) / 2.0, float(dz) / 2.0
    # 5 faces: bottom, back, front inclined, left, right
    verts = np.array([
        # Bottom (-Y)
        -x, -y, -z,  0.0, -1.0,  0.0, 0.0, 0.0,
         x, -y, -z,  0.0, -1.0,  0.0, 1.0, 0.0,
         x, -y,  z,  0.0, -1.0,  0.0, 1.0, 1.0,
        -x, -y,  z,  0.0, -1.0,  0.0, 0.0, 1.0,
        # Back (-Z)
        -x, -y, -z,  0.0,  0.0, -1.0, 0.0, 0.0,
        -x,  y, -z,  0.0,  0.0, -1.0, 0.0, 1.0,
         x,  y, -z,  0.0,  0.0, -1.0, 1.0, 1.0,
         x, -y, -z,  0.0,  0.0, -1.0, 1.0, 0.0,
        # Slanted Front
        -x, -y,  z,  0.0,  0.7071, 0.7071, 0.0, 0.0,
         x, -y,  z,  0.0,  0.7071, 0.7071, 1.0, 0.0,
         x,  y, -z,  0.0,  0.7071, 0.7071, 1.0, 1.0,
        -x,  y, -z,  0.0,  0.7071, 0.7071, 0.0, 1.0,
        # Left (-X)
        -x, -y, -z, -1.0,  0.0,  0.0, 0.0, 0.0,
        -x, -y,  z, -1.0,  0.0,  0.0, 1.0, 0.0,
        -x,  y, -z, -1.0,  0.0,  0.0, 0.0, 1.0,
        # Right (+X)
         x, -y, -z,  1.0,  0.0,  0.0, 0.0, 0.0,
         x,  y, -z,  1.0,  0.0,  0.0, 0.0, 1.0,
         x, -y,  z,  1.0,  0.0,  0.0, 1.0, 0.0,
    ], dtype=np.float32)

    indices = np.array([
         0,  1,  2,   0,  2,  3,  # Bottom
         4,  5,  6,   4,  6,  7,  # Back
         8,  9, 10,   8, 10, 11,  # Slanted
        12, 13, 14,              # Left Tri
        15, 16, 17               # Right Tri
    ], dtype=np.uint32)

    return verts.reshape((-1, 8)), indices


def generate_3d_box_binary(size: float = 304.8) -> bytes:
    """Generates binary full-sync XBF frame for a canonical box solid."""
    verts, indices = generate_box_vbo(size, size, size)
    from src.server.stream_encoder import StreamEncoder, FormatType
    return StreamEncoder.encode_full_sync(verts, indices, FormatType.NATIVE_XBF)


def generate_pyramid_vbo(base_size: float = 200.0, height: float = 200.0) -> Tuple[np.ndarray, np.ndarray]:
    """Generates a 4-sided square pyramid with flat face normals."""
    b = float(base_size) / 2.0
    h = float(height) / 2.0
    apex = np.array([0.0, h, 0.0], dtype=np.float32)
    c = [
        np.array([-b, -h,  b], dtype=np.float32),
        np.array([ b, -h,  b], dtype=np.float32),
        np.array([ b, -h, -b], dtype=np.float32),
        np.array([-b, -h, -b], dtype=np.float32),
    ]
    verts, indices = [], []
    # 4 triangular sides
    for i in range(4):
        p0, p1 = c[i], c[(i + 1) % 4]
        n = np.cross(p1 - p0, apex - p0)
        nl = float(np.linalg.norm(n) or 1.0)
        n = n / nl
        idx0 = len(verts)
        verts.append([p0[0], p0[1], p0[2], n[0], n[1], n[2], 0.0, 0.0])
        verts.append([p1[0], p1[1], p1[2], n[0], n[1], n[2], 1.0, 0.0])
        verts.append([apex[0], apex[1], apex[2], n[0], n[1], n[2], 0.5, 1.0])
        indices.extend([idx0, idx0 + 1, idx0 + 2])
    # Base quad (-Y)
    b0 = len(verts)
    for p, uv in zip(c, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        verts.append([p[0], p[1], p[2], 0.0, -1.0, 0.0, float(uv[0]), float(uv[1])])
    indices.extend([b0, b0 + 2, b0 + 1, b0, b0 + 3, b0 + 2])
    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def generate_ellipsoid_vbo(rx: float = 150.0, ry: float = 100.0, rz: float = 80.0, u_segs: int = 24, v_segs: int = 16) -> Tuple[np.ndarray, np.ndarray]:
    """Generates a smooth UV ellipsoid with analytical outward normals."""
    rx, ry, rz = max(1e-3, float(rx)), max(1e-3, float(ry)), max(1e-3, float(rz))
    verts, indices = [], []
    for iv in range(v_segs + 1):
        v = iv / v_segs
        phi = math.pi * v
        sp, cp = math.sin(phi), math.cos(phi)
        for iu in range(u_segs + 1):
            u = iu / u_segs
            theta = 2.0 * math.pi * u
            st, ct = math.sin(theta), math.cos(theta)
            px, py, pz = rx * sp * ct, ry * cp, rz * sp * st
            nx, ny, nz = (sp * ct) / rx, cp / ry, (sp * st) / rz
            nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            verts.append([px, py, pz, nx / nl, ny / nl, nz / nl, u, v])
    row = u_segs + 1
    for iv in range(v_segs):
        for iu in range(u_segs):
            a = iv * row + iu
            b = a + row
            c = a + 1
            d = b + 1
            indices.extend([a, c, b, c, d, b])
    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def generate_tube_vbo(outer_radius: float = 100.0, wall_thickness: float = 15.0, length: float = 200.0, segments: int = 32) -> Tuple[np.ndarray, np.ndarray]:
    """Generates a hollow cylindrical tube (outer wall, inner wall, top & bottom annular caps)."""
    ro = max(1.0, float(outer_radius))
    ri = max(0.5, min(ro - 0.1, ro - float(wall_thickness)))
    h = float(length) / 2.0
    verts, indices = [], []

    # Outer wall
    o_base = len(verts)
    for i in range(segments + 1):
        th = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(th), math.sin(th)
        verts.append([ro * ct, -h, ro * st, ct, 0.0, st, i / segments, 0.0])
        verts.append([ro * ct,  h, ro * st, ct, 0.0, st, i / segments, 1.0])
    for i in range(segments):
        v0 = o_base + i * 2
        indices.extend([v0, v0 + 2, v0 + 1, v0 + 1, v0 + 2, v0 + 3])

    # Inner wall (inward normals, reversed winding)
    i_base = len(verts)
    for i in range(segments + 1):
        th = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(th), math.sin(th)
        verts.append([ri * ct, -h, ri * st, -ct, 0.0, -st, i / segments, 0.0])
        verts.append([ri * ct,  h, ri * st, -ct, 0.0, -st, i / segments, 1.0])
    for i in range(segments):
        v0 = i_base + i * 2
        indices.extend([v0, v0 + 1, v0 + 2, v0 + 1, v0 + 3, v0 + 2])

    # Top annular cap (+Y)
    t_base = len(verts)
    for i in range(segments + 1):
        th = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(th), math.sin(th)
        verts.append([ri * ct, h, ri * st, 0.0, 1.0, 0.0, 0.5 + 0.3 * ct, 0.5 + 0.3 * st])
        verts.append([ro * ct, h, ro * st, 0.0, 1.0, 0.0, 0.5 + 0.5 * ct, 0.5 + 0.5 * st])
    for i in range(segments):
        v0 = t_base + i * 2
        indices.extend([v0, v0 + 1, v0 + 2, v0 + 1, v0 + 3, v0 + 2])

    # Bottom annular cap (-Y)
    b_base = len(verts)
    for i in range(segments + 1):
        th = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(th), math.sin(th)
        verts.append([ri * ct, -h, ri * st, 0.0, -1.0, 0.0, 0.5 + 0.3 * ct, 0.5 + 0.3 * st])
        verts.append([ro * ct, -h, ro * st, 0.0, -1.0, 0.0, 0.5 + 0.5 * ct, 0.5 + 0.5 * st])
    for i in range(segments):
        v0 = b_base + i * 2
        indices.extend([v0, v0 + 2, v0 + 1, v0 + 1, v0 + 2, v0 + 3])

    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def generate_ellipse_vbo(semi_major: float = 140.0, semi_minor: float = 80.0, height: float = 60.0, segments: int = 36) -> Tuple[np.ndarray, np.ndarray]:
    """Generates an extruded elliptical prism."""
    a, b = max(1.0, float(semi_major)), max(1.0, float(semi_minor))
    h = float(height) / 2.0
    verts, indices = [], []
    base_idx = len(verts)
    for i in range(segments + 1):
        th = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(th), math.sin(th)
        nx, nz = ct / a, st / b
        nl = math.sqrt(nx * nx + nz * nz) or 1.0
        verts.append([a * ct, -h, b * st, nx / nl, 0.0, nz / nl, i / segments, 0.0])
        verts.append([a * ct,  h, b * st, nx / nl, 0.0, nz / nl, i / segments, 1.0])
    for i in range(segments):
        v0 = base_idx + i * 2
        indices.extend([v0, v0 + 2, v0 + 1, v0 + 1, v0 + 2, v0 + 3])

    tc = len(verts)
    verts.append([0.0, h, 0.0, 0.0, 1.0, 0.0, 0.5, 0.5])
    ts = len(verts)
    for i in range(segments + 1):
        th = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(th), math.sin(th)
        verts.append([a * ct, h, b * st, 0.0, 1.0, 0.0, 0.5 + 0.5 * ct, 0.5 + 0.5 * st])
    for i in range(segments):
        indices.extend([tc, ts + i, ts + i + 1])

    bc = len(verts)
    verts.append([0.0, -h, 0.0, 0.0, -1.0, 0.0, 0.5, 0.5])
    bs = len(verts)
    for i in range(segments + 1):
        th = 2.0 * math.pi * (i / segments)
        ct, st = math.cos(th), math.sin(th)
        verts.append([a * ct, -h, b * st, 0.0, -1.0, 0.0, 0.5 + 0.5 * ct, 0.5 + 0.5 * st])
    for i in range(segments):
        indices.extend([bc, bs + i + 1, bs + i])

    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)
