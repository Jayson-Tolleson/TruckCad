import io
import os
import struct
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from src.core.header import XBFHeader
from src.core.protocol import AttributeMask, CommandID, FormatType
from src.importers.base import BaseImporter, ImportResult


class TrimeshImporter(BaseImporter):
    """
    High-performance mesh ingestion engine for STL, OBJ, PLY, and OFF files.
    
    Features:
    - Non-manifold topology repair and degenerate face removal.
    - Consistent counter-clockwise winding order normalization.
    - Automatic uniform vertex normal generation if omitted.
    - Single-pass zero-copy packing into 32-byte interleaved float32 arrays.
    """

    def supported_extensions(self) -> List[str]:
        return [".stl", ".obj", ".ply", ".off", ".dae", ".glb", ".gltf"]

    def import_bytes(self, data: bytes, filename: str = "", **kwargs) -> ImportResult:
        """Parses polygonal mesh data into an interleaved ImportResult."""
        ext = os.path.splitext(filename)[1].lower() if filename else ".stl"
        
        try:
            import trimesh
            return self._import_with_trimesh(data, ext, filename, **kwargs)
        except ImportError:
            # Built-in pure python mesh parser fallback
            if ext == ".stl":
                return self._parse_stl_native(data, filename)
            elif ext == ".obj":
                return self._parse_obj_native(data, filename)
            else:
                return self._parse_stl_native(data, filename)

    def _import_with_trimesh(self, data: bytes, ext: str, filename: str, **kwargs) -> ImportResult:
        """Trimesh-backed geometry ingestion with topological repairs."""
        progress_cb = kwargs.get("progress_cb")
        def _report(stage: str, detail: str = "", pct: int = 0):
            if callable(progress_cb):
                try:
                    progress_cb(stage, detail, int(max(0, min(100, pct))))
                except Exception:
                    pass

        _report("Parsing mesh geometry", f"Loading {os.path.basename(filename)} ({len(data)/1048576:.1f} MB)", 15)
        import trimesh
        file_obj = io.BytesIO(data)
        file_type = ext.lstrip(".")
        loaded = trimesh.load(file_obj, file_type=file_type, force="mesh")

        if isinstance(loaded, trimesh.Scene):
            mesh = trimesh.util.concatenate([g for g in loaded.geometry.values() if isinstance(g, trimesh.Trimesh)])
        else:
            mesh = loaded

        _report("Repairing mesh topology", "Removing degenerate & duplicate faces", 42)
        # Repair geometry (compatible with trimesh 3.x, 4.x, and 5.x)
        if hasattr(mesh, "nondegenerate_faces"):
            mesh.update_faces(mesh.nondegenerate_faces())
        elif hasattr(mesh, "remove_degenerate_faces"):
            mesh.remove_degenerate_faces()
        if hasattr(mesh, "unique_faces"):
            mesh.update_faces(mesh.unique_faces())
        elif hasattr(mesh, "remove_duplicate_faces"):
            mesh.remove_duplicate_faces()
        mesh.remove_unreferenced_vertices()
        _report("Checking winding & normals", f"{len(mesh.vertices):,} verts, {len(mesh.faces):,} faces", 65)
        if not mesh.is_winding_consistent:
            try:
                mesh.fix_normals()
            except Exception:
                pass

        positions = np.ascontiguousarray(mesh.vertices, dtype=np.float32)
        normals = np.ascontiguousarray(mesh.vertex_normals, dtype=np.float32)
        
        # Extract UV coordinates if available
        if hasattr(mesh.visual, "uv") and mesh.visual.uv is not None and len(mesh.visual.uv) == len(positions):
            uvs = np.ascontiguousarray(mesh.visual.uv, dtype=np.float32)
        else:
            uvs = np.zeros((len(positions), 2), dtype=np.float32)

        indices = np.ascontiguousarray(mesh.faces.flatten(), dtype=np.uint32)

        # Invert winding if transform matrix has negative determinant
        transform = kwargs.get("transform_matrix", None)
        indices = self.apply_handedness_rule(indices, transform)

        _report("Packing VBO buffer", f"{len(positions):,} vertices (32-byte stride)", 88)
        interleaved = self.build_interleaved_buffer(positions, normals, uvs)
        b_min, b_max, extents, center = self.compute_bounds(positions)

        vol_cm3 = float(mesh.volume) / 1000.0 if mesh.is_volume and mesh.volume > 0 else 0.0
        area_cm2 = float(mesh.area) / 100.0 if mesh.area > 0 else 0.0

        mask = AttributeMask.build_mask(AttributeMask.POSITION | AttributeMask.NORMAL | AttributeMask.UV)
        header = XBFHeader(
            format_type=FormatType.TRIANGULATED_MESH,
            vertex_count=len(interleaved),
            index_count=len(indices),
            interleaved_stride=32,
            command_id=CommandID.FULL_SYNC,
            attribute_mask=mask,
        )

        return ImportResult(
            header=header,
            vertices=interleaved,
            indices=indices,
            bbox_min=b_min,
            bbox_max=b_max,
            center=center,
            extents=extents,
            volume_cm3=vol_cm3,
            surface_area_cm2=area_cm2,
            metadata={"importer": "Trimesh", "source": filename, "is_watertight": bool(mesh.is_watertight)}
        )

    def _parse_stl_native(self, data: bytes, filename: str) -> ImportResult:
        """Fast built-in STL parser (Binary and ASCII)."""
        if len(data) >= 84 and not data[:5].lower().startswith(b"solid"):
            return self._parse_binary_stl(data, filename)
        try:
            return self._parse_ascii_stl(data, filename)
        except Exception:
            return self._parse_binary_stl(data, filename)

    def _parse_binary_stl(self, data: bytes, filename: str) -> ImportResult:
        """Binary STL parser unpacker."""
        if len(data) < 84:
            return self._empty_result(filename)
        num_triangles = struct.unpack("<I", data[80:84])[0]
        expected_len = 84 + num_triangles * 50
        if len(data) < expected_len:
            num_triangles = (len(data) - 84) // 50

        # Fast NumPy structured array extraction
        dtype = np.dtype([
            ("normal", "<f4", (3,)),
            ("v0", "<f4", (3,)),
            ("v1", "<f4", (3,)),
            ("v2", "<f4", (3,)),
            ("attr", "<u2")
        ])
        raw_records = np.frombuffer(data[84:84 + num_triangles * 50], dtype=dtype)

        v0 = raw_records["v0"]
        v1 = raw_records["v1"]
        v2 = raw_records["v2"]
        normals = raw_records["normal"]

        # Stack all vertices (3 vertices per triangle)
        verts = np.empty((num_triangles * 3, 3), dtype=np.float32)
        verts[0::3] = v0
        verts[1::3] = v1
        verts[2::3] = v2

        # Repeat face normals across all 3 vertices
        vert_normals = np.repeat(normals, 3, axis=0).astype(np.float32)
        uvs = np.zeros((len(verts), 2), dtype=np.float32)

        interleaved = self.build_interleaved_buffer(verts, vert_normals, uvs)
        indices = np.arange(num_triangles * 3, dtype=np.uint32)
        b_min, b_max, extents, center = self.compute_bounds(verts)

        mask = AttributeMask.build_mask(AttributeMask.POSITION | AttributeMask.NORMAL)
        header = XBFHeader(
            format_type=FormatType.TRIANGULATED_MESH,
            vertex_count=len(interleaved),
            index_count=len(indices),
            interleaved_stride=32,
            command_id=CommandID.FULL_SYNC,
            attribute_mask=mask,
        )

        return ImportResult(
            header=header,
            vertices=interleaved,
            indices=indices,
            bbox_min=b_min,
            bbox_max=b_max,
            center=center,
            extents=extents,
            metadata={"importer": "Native_Binary_STL", "source": filename}
        )

    def _parse_ascii_stl(self, data: bytes, filename: str) -> ImportResult:
        """ASCII STL parser."""
        text = data.decode("latin-1", errors="replace")
        lines = text.splitlines()
        vertices: List[List[float]] = []
        normals: List[List[float]] = []
        curr_normal = [0.0, 0.0, 1.0]

        for line in lines:
            parts = line.strip().split()
            if not parts:
                continue
            if parts[0] == "facet" and len(parts) >= 5 and parts[1] == "normal":
                curr_normal = [float(parts[2]), float(parts[3]), float(parts[4])]
            elif parts[0] == "vertex" and len(parts) >= 4:
                vertices.append([float(parts[1]), float(parts[2]), float(parts[3])])
                normals.append(list(curr_normal))

        verts_np = np.array(vertices, dtype=np.float32) if vertices else np.zeros((0, 3), dtype=np.float32)
        norms_np = np.array(normals, dtype=np.float32) if normals else np.zeros((0, 3), dtype=np.float32)
        uvs_np = np.zeros((len(verts_np), 2), dtype=np.float32)

        interleaved = self.build_interleaved_buffer(verts_np, norms_np, uvs_np)
        indices = np.arange(len(verts_np), dtype=np.uint32)
        b_min, b_max, extents, center = self.compute_bounds(verts_np)

        header = XBFHeader(
            format_type=FormatType.TRIANGULATED_MESH,
            vertex_count=len(interleaved),
            index_count=len(indices),
            interleaved_stride=32,
            command_id=CommandID.FULL_SYNC,
            attribute_mask=AttributeMask.POSITION | AttributeMask.NORMAL,
        )

        return ImportResult(
            header=header,
            vertices=interleaved,
            indices=indices,
            bbox_min=b_min,
            bbox_max=b_max,
            center=center,
            extents=extents,
            metadata={"importer": "Native_ASCII_STL", "source": filename}
        )

    def _parse_obj_native(self, data: bytes, filename: str) -> ImportResult:
        """Built-in Wavefront OBJ parser with quad-to-triangle fan conversion."""
        text = data.decode("latin-1", errors="replace")
        positions: List[List[float]] = []
        normals: List[List[float]] = []
        uvs: List[List[float]] = []
        face_indices: List[int] = []

        for line in text.splitlines():
            parts = line.strip().split()
            if not parts or parts[0].startswith("#"):
                continue
            if parts[0] == "v" and len(parts) >= 4:
                positions.append([float(parts[1]), float(parts[2]), float(parts[3])])
            elif parts[0] == "vn" and len(parts) >= 4:
                normals.append([float(parts[1]), float(parts[2]), float(parts[3])])
            elif parts[0] == "vt" and len(parts) >= 3:
                uvs.append([float(parts[1]), float(parts[2])])
            elif parts[0] == "f" and len(parts) >= 4:
                # Parse polygon vertex indices (1-based to 0-based)
                f_v = [int(p.split("/")[0]) - 1 for p in parts[1:]]
                for i in range(1, len(f_v) - 1):
                    face_indices.extend([f_v[0], f_v[i], f_v[i + 1]])

        pos_np = np.array(positions, dtype=np.float32) if positions else np.zeros((0, 3), dtype=np.float32)
        norm_np = np.array(normals, dtype=np.float32) if len(normals) == len(pos_np) else None
        uv_np = np.array(uvs, dtype=np.float32) if len(uvs) == len(pos_np) else None

        interleaved = self.build_interleaved_buffer(pos_np, norm_np, uv_np)
        indices_np = np.array(face_indices, dtype=np.uint32) if face_indices else np.zeros(0, dtype=np.uint32)
        b_min, b_max, extents, center = self.compute_bounds(pos_np)

        header = XBFHeader(
            format_type=FormatType.TRIANGULATED_MESH,
            vertex_count=len(interleaved),
            index_count=len(indices_np),
            interleaved_stride=32,
            command_id=CommandID.FULL_SYNC,
            attribute_mask=AttributeMask.POSITION | AttributeMask.NORMAL,
        )

        return ImportResult(
            header=header,
            vertices=interleaved,
            indices=indices_np,
            bbox_min=b_min,
            bbox_max=b_max,
            center=center,
            extents=extents,
            metadata={"importer": "Native_OBJ", "source": filename}
        )

    def _empty_result(self, filename: str) -> ImportResult:
        header = XBFHeader(vertex_count=0, index_count=0)
        return ImportResult(
            header=header,
            vertices=np.zeros((0, 8), dtype=np.float32),
            indices=np.zeros(0, dtype=np.uint32),
            metadata={"importer": "Empty", "source": filename}
        )
