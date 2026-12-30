"""
GeoParametric3D Analytical Signed Distance Functions (SDF)
Section 5: Formulaic N-Gons with Holes & CSG Difference Evaluation.
"""
import math
from typing import List, Tuple, Dict, Any, Union, Optional
import numpy as np


def regular_ngon_sdf(
    p: Union[Tuple[float, float], List[float], np.ndarray],
    r: float,
    n: int
) -> Union[float, np.ndarray]:
    """
    Computes the exact 2D Signed Distance Function for a regular N-gon with circumradius r and n sides.
    
    Formula:
      f_Ngon(p, r, N) = ( cos(pi/N) * ||p|| * cos( ((atan2(y, x) + pi/N) mod (2*pi/N)) - pi/N ) ) - r
    """
    if n < 3:
        raise ValueError(f"N-gon must have at least 3 sides, got {n}")
    if r <= 0.0:
        raise ValueError(f"Circumradius r must be strictly positive, got {r}")

    pi_over_n = math.pi / float(n)
    two_pi_over_n = 2.0 * math.pi / float(n)
    cos_pi_over_n = math.cos(pi_over_n)

    if isinstance(p, np.ndarray) and p.ndim > 1:
        x = p[..., 0]
        y = p[..., 1]
        norm_p = np.hypot(x, y)
        angle = np.arctan2(y, x)
        folded_angle = ((angle + pi_over_n) % two_pi_over_n) - pi_over_n
        return (cos_pi_over_n * norm_p * np.cos(folded_angle)) - float(r)
    else:
        x = float(p[0])
        y = float(p[1])
        norm_p = math.hypot(x, y)
        angle = math.atan2(y, x)
        folded_angle = ((angle + pi_over_n) % two_pi_over_n) - pi_over_n
        return (cos_pi_over_n * norm_p * math.cos(folded_angle)) - float(r)


def csg_hole_subtraction(
    p: Union[Tuple[float, float], List[float], np.ndarray],
    ngon_dist: Union[float, np.ndarray],
    holes: List[Tuple[float, float, float]]
) -> Union[float, np.ndarray]:
    """
    Applies Constructive Solid Geometry (CSG) hole subtraction via max(A, -B) on interior holes.
    Each hole is specified as (cx, cy, radius).
    
    Formula:
      SDF_Final(p) = max( f_Ngon(p, r, N), max_{i=1..M} ( r_i - ||p - c_i|| ) )
    """
    if not holes:
        return ngon_dist

    if isinstance(p, np.ndarray) and p.ndim > 1:
        final_sdf = np.array(ngon_dist, copy=True)
        for cx, cy, radius in holes:
            dist_to_center = np.hypot(p[..., 0] - cx, p[..., 1] - cy)
            hole_subtraction = float(radius) - dist_to_center
            final_sdf = np.maximum(final_sdf, hole_subtraction)
        return final_sdf
    else:
        x = float(p[0])
        y = float(p[1])
        final_sdf = float(ngon_dist)
        for cx, cy, radius in holes:
            dist_to_center = math.hypot(x - cx, y - cy)
            hole_subtraction = float(radius) - dist_to_center
            final_sdf = max(final_sdf, hole_subtraction)
        return final_sdf


def evaluate_ngon_with_holes(
    p: Union[Tuple[float, float], List[float], np.ndarray],
    r: float,
    n: int,
    holes: Optional[List[Tuple[float, float, float]]] = None
) -> Union[float, np.ndarray]:
    """
    Convenience function to evaluate an analytical regular N-gon with multiple circular holes.
    """
    dist_ngon = regular_ngon_sdf(p, r, n)
    if holes:
        return csg_hole_subtraction(p, dist_ngon, holes)
    return dist_ngon


def generate_bounding_quad(bounds_radius: float) -> np.ndarray:
    """
    Generates 2-triangle bounding quad vertices for fragment shader SDF raymarching.
    Returns a (6, 3) float32 array representing 2 triangles covering [-R, R] in XY.
    """
    r = float(bounds_radius)
    # Two triangles forming a quad: [-r, -r], [r, -r], [r, r], [-r, -r], [r, r], [-r, r]
    vertices = np.array([
        [-r, -r, 0.0],
        [ r, -r, 0.0],
        [ r,  r, 0.0],
        [-r, -r, 0.0],
        [ r,  r, 0.0],
        [-r,  r, 0.0],
    ], dtype=np.float32)
    return vertices


def _simplify_collinear_loop(pts: np.ndarray, angle_tol: float = 1e-4) -> np.ndarray:
    """Removes redundant collinear vertices along straight boundary edges."""
    if len(pts) <= 3:
        return pts
    keep = []
    n = len(pts)
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p_curr = pts[i]
        p_next = pts[(i + 1) % n]
        v1 = p_curr - p_prev
        v2 = p_next - p_curr
        l1 = np.linalg.norm(v1)
        l2 = np.linalg.norm(v2)
        if l1 < 1e-9 or l2 < 1e-9:
            continue
        cross_norm = np.linalg.norm(np.cross(v1 / l1, v2 / l2))
        if cross_norm > angle_tol:
            keep.append(p_curr)
    return np.array(keep, dtype=np.float32) if len(keep) >= 3 else pts


def _polygon_area_2d(pts: np.ndarray, normal: np.ndarray) -> float:
    """Computes absolute 2D projected area of a coplanar 3D polygon loop."""
    if len(pts) < 3:
        return 0.0
    n = normal / (np.linalg.norm(normal) or 1.0)
    ref = np.array([1.0, 0.0, 0.0], dtype=np.float32) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
    u = np.cross(n, ref)
    u /= (np.linalg.norm(u) or 1.0)
    v = np.cross(n, u)
    origin = pts[0]
    rel = pts - origin
    x = rel @ u
    y = rel @ v
    return float(0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _solve_cluster_batch(args):
    """Top-level picklable worker that dissolves a batch of coplanar triangle clusters."""
    weld_pos, batch, simplify_collinear = args
    out = []
    for cluster_tris, cluster_norm in batch:
        edge_counts = {}
        directed_edges = []
        for tri in cluster_tris:
            for i in range(3):
                u, v = int(tri[i]), int(tri[(i + 1) % 3])
                if u == v:
                    continue
                undir = (u, v) if u < v else (v, u)
                edge_counts[undir] = edge_counts.get(undir, 0) + 1
                directed_edges.append((u, v))

        boundary = [e for e in directed_edges if edge_counts[(e[0], e[1]) if e[0] < e[1] else (e[1], e[0])] == 1]
        if not boundary:
            continue

        adj = {}
        for u, v in boundary:
            adj.setdefault(u, []).append(v)

        visited = set()
        loops_with_area = []

        for start_node in adj:
            for next_node in adj[start_node]:
                if (start_node, next_node) in visited:
                    continue
                loop_idx = [start_node]
                curr = next_node
                visited.add((start_node, next_node))
                closed = False

                while curr in adj:
                    loop_idx.append(curr)
                    if curr == start_node:
                        closed = True
                        break
                    found = False
                    for cand in adj[curr]:
                        if (curr, cand) not in visited:
                            visited.add((curr, cand))
                            curr = cand
                            found = True
                            break
                    if not found:
                        break

                if closed and len(loop_idx) >= 4:
                    pts_arr = weld_pos[loop_idx[:-1]]
                    if simplify_collinear:
                        pts_arr = _simplify_collinear_loop(pts_arr)
                    if len(pts_arr) >= 3:
                        area = _polygon_area_2d(pts_arr, cluster_norm)
                        if area > 1e-8:
                            loops_with_area.append((area, pts_arr.tolist()))

        if loops_with_area:
            loops_with_area.sort(key=lambda item: item[0], reverse=True)
            out.append({
                "type": "N_GON_POLYGON_3D",
                "normal": [float(cluster_norm[0]), float(cluster_norm[1]), float(cluster_norm[2])],
                "outer": loops_with_area[0][1],
                "inner": [lp[1] for lp in loops_with_area[1:]],
                "has_holes": len(loops_with_area) > 1,
                "area": loops_with_area[0][0],
            })
    return out


def dissolve_coplanar_triangles(
    vertices: np.ndarray,
    triangles: np.ndarray,
    normal_tolerance: float = 0.01,
    plane_tolerance: float = 0.05,
    weld_tolerance: float = 1e-3,
    simplify_collinear: bool = True,
    parallel: bool = True,
    max_workers: Optional[int] = None,
    progress_cb: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """
    N-Gon Boundary Dissolver with optional multi-process parallelism:
    1. Welds coincident vertex positions (handles STL triangle soup).
    2. Clusters triangles by both unit normal AND signed plane offset d = n . p0.
    3. Extracts unmatched boundary edges across worker processes for large meshes.
    4. Simplifies collinear edge points and sorts outer vs inner void loops by area.
    """
    import os
    from concurrent.futures import ProcessPoolExecutor

    if len(vertices) == 0 or len(triangles) == 0:
        return []

    def _report(stage: str, detail: str = "", pct: int = 0):
        if callable(progress_cb):
            try:
                progress_cb(stage, detail, int(max(0, min(100, pct))))
            except Exception:
                pass

    raw_pos = np.ascontiguousarray(vertices[:, 0:3], dtype=np.float32)
    tris_raw = np.ascontiguousarray(triangles, dtype=np.int64).reshape((-1, 3))

    _report("Welding vertices", f"{len(raw_pos):,} raw vertices, {len(tris_raw):,} triangles", 8)
    inv_weld = 1.0 / max(weld_tolerance, 1e-6)
    quant_pos = np.round(raw_pos * inv_weld).astype(np.int64)
    _, unique_idx, inverse_map = np.unique(quant_pos, axis=0, return_index=True, return_inverse=True)
    weld_pos = raw_pos[unique_idx]
    tris = inverse_map[tris_raw]

    _report("Computing face normals & planes", f"{len(weld_pos):,} unique welded vertices", 22)
    p0 = weld_pos[tris[:, 0]]
    p1 = weld_pos[tris[:, 1]]
    p2 = weld_pos[tris[:, 2]]
    cross = np.cross(p1 - p0, p2 - p0)
    areas = np.linalg.norm(cross, axis=1) * 0.5

    valid = areas > 1e-9
    tris = tris[valid]
    if len(tris) == 0:
        return []
    normals = cross[valid] / (2.0 * areas[valid, np.newaxis])
    offsets = np.sum(normals * p0[valid], axis=1)

    n_step = max(normal_tolerance, 1e-4)
    d_step = max(plane_tolerance, 1e-4)
    n_quant = np.round(normals / n_step).astype(np.int64)
    d_quant = np.round(offsets / d_step).astype(np.int64)

    clusters: Dict[Tuple[int, int, int, int], List[int]] = {}
    for idx in range(len(tris)):
        key = (int(n_quant[idx, 0]), int(n_quant[idx, 1]), int(n_quant[idx, 2]), int(d_quant[idx]))
        clusters.setdefault(key, []).append(idx)

    work_items = []
    for _, tri_indices in clusters.items():
        cluster_norm = np.mean(normals[tri_indices], axis=0)
        n_len = np.linalg.norm(cluster_norm)
        if n_len < 1e-9:
            continue
        cluster_norm = (cluster_norm / n_len).astype(np.float32)
        work_items.append((tris[tri_indices], cluster_norm))

    if not work_items:
        return []

    total_clusters = len(work_items)
    use_pool = parallel and len(tris) >= 40000 and total_clusters >= 16
    ngon_results: List[Dict[str, Any]] = []

    if use_pool:
        cpu_budget = max(1, (os.cpu_count() or 2) - 1)  # Reserve 1 core for HTTP/WS responsiveness
        workers = max(1, min(max_workers or cpu_budget, 8, total_clusters))
        chunk_size = max(1, (total_clusters + workers - 1) // workers)
        batches = [
            (weld_pos, work_items[i:i + chunk_size], simplify_collinear)
            for i in range(0, total_clusters, chunk_size)
        ]
        _report("Dissolving coplanar faces", f"{total_clusters:,} plane clusters across {workers} workers", 40)
        try:
            done_batches = 0
            with ProcessPoolExecutor(max_workers=workers) as pool:
                for batch_res in pool.map(_solve_cluster_batch, batches):
                    ngon_results.extend(batch_res)
                    done_batches += 1
                    pct = 40 + int(55 * (done_batches / len(batches)))
                    _report("Dissolving coplanar faces", f"batch {done_batches}/{len(batches)} ({len(ngon_results):,} N-gon faces)", pct)
        except Exception:
            _report("Dissolving coplanar faces", f"single-process fallback ({total_clusters:,} clusters)", 45)
            ngon_results = _solve_cluster_batch((weld_pos, work_items, simplify_collinear))
    else:
        step = max(1, total_clusters // 12)
        _report("Dissolving coplanar faces", f"0 / {total_clusters:,} plane clusters", 40)
        for i in range(0, total_clusters, step):
            sub_batch = work_items[i:i + step]
            ngon_results.extend(_solve_cluster_batch((weld_pos, sub_batch, simplify_collinear)))
            done_c = min(total_clusters, i + len(sub_batch))
            pct = 40 + int(55 * (done_c / total_clusters))
            _report("Dissolving coplanar faces", f"{done_c:,} / {total_clusters:,} clusters ({len(ngon_results):,} N-gon faces)", pct)

    for counter, item in enumerate(ngon_results, start=1):
        item["face_id"] = f"Face_Planar_NGon_{counter}"

    _report("N-gon dissolution complete", f"{len(tris):,} tris -> {len(ngon_results):,} planar N-gon faces", 100)
    return ngon_results
