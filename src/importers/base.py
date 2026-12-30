import abc
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from src.core.header import XBFHeader
from src.core.protocol import AttributeMask, CommandID, FormatType


@dataclass
class PlanarLoop:
    """Represents a closed boundary or inner void loop on a planar CAD face."""
    points: np.ndarray  # Shape (K, 3), float32
    is_outer: bool = True
    plane_normal: Tuple[float, float, float] = (0.0, 0.0, 1.0)
    plane_origin: Tuple[float, float, float] = (0.0, 0.0, 0.0)


@dataclass
class ImportResult:
    """
    Normalized result container produced by any CAD/Mesh ingestion engine.
    Vertices are guaranteed to be C-contiguous interleaved float32 arrays
    with 32-byte stride: [PosX, PosY, PosZ, NormX, NormY, NormZ, U, V].
    """
    header: XBFHeader
    vertices: np.ndarray          # Shape (N, 8), dtype=float32
    indices: np.ndarray           # Shape (M,), dtype=uint32
    bbox_min: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    bbox_max: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    center: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    extents: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    volume_cm3: float = 0.0
    surface_area_cm2: float = 0.0
    planar_loops: List[PlanarLoop] = field(default_factory=list)
    face_groups: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def vertex_bytes(self) -> bytes:
        return self.vertices.tobytes()

    @property
    def index_bytes(self) -> bytes:
        return self.indices.tobytes()

    def to_xbf_bytes(self) -> bytes:
        """Serializes the full payload into contiguous [64B Header | Vertices | Indices]."""
        hdr_bytes = self.header.pack()
        return hdr_bytes + self.vertex_bytes + self.index_bytes


class BaseImporter(abc.ABC):
    """Abstract base class for polymorphic geometry ingestion engines."""

    @abc.abstractmethod
    def supported_extensions(self) -> List[str]:
        """Returns list of supported lowercase file extensions (e.g. ['.step', '.stp'])."""
        pass

    @abc.abstractmethod
    def import_bytes(self, data: bytes, filename: str = "", **kwargs) -> ImportResult:
        """Parses binary or text source data into a normalized ImportResult."""
        pass

    def import_file(self, file_path: str, **kwargs) -> ImportResult:
        """Loads a file from disk and parses it."""
        with open(file_path, "rb") as f:
            data = f.read()
        return self.import_bytes(data, filename=file_path, **kwargs)

    @staticmethod
    def build_interleaved_buffer(
        positions: np.ndarray,
        normals: Optional[np.ndarray] = None,
        uvs: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """
        Packs separate position (N,3), normal (N,3), and UV (N,2) arrays
        into a single C-contiguous Float32 array of shape (N, 8) with 32-byte stride.
        """
        n_verts = len(positions)
        if n_verts == 0:
            return np.zeros((0, 8), dtype=np.float32)

        pos_f32 = np.ascontiguousarray(positions, dtype=np.float32).reshape((n_verts, 3))

        if normals is None or len(normals) != n_verts:
            norm_f32 = np.zeros((n_verts, 3), dtype=np.float32)
            norm_f32[:, 2] = 1.0
        else:
            norm_f32 = np.ascontiguousarray(normals, dtype=np.float32).reshape((n_verts, 3))

        if uvs is None or len(uvs) != n_verts:
            uv_f32 = np.zeros((n_verts, 2), dtype=np.float32)
        else:
            uv_f32 = np.ascontiguousarray(uvs, dtype=np.float32).reshape((n_verts, 2))

        interleaved = np.empty((n_verts, 8), dtype=np.float32)
        interleaved[:, 0:3] = pos_f32
        interleaved[:, 3:6] = norm_f32
        interleaved[:, 6:8] = uv_f32
        return np.ascontiguousarray(interleaved, dtype=np.float32)

    @staticmethod
    def compute_bounds(positions: np.ndarray) -> Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
        """Computes (min_xyz, max_xyz, extents, center) from positions array."""
        if len(positions) == 0:
            return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        pos = positions[:, 0:3] if positions.ndim == 2 and positions.shape[1] >= 3 else positions
        b_min = np.min(pos, axis=0)
        b_max = np.max(pos, axis=0)
        extents = b_max - b_min
        center = (b_min + b_max) * 0.5
        return (
            (float(b_min[0]), float(b_min[1]), float(b_min[2])),
            (float(b_max[0]), float(b_max[1]), float(b_max[2])),
            (float(extents[0]), float(extents[1]), float(extents[2])),
            (float(center[0]), float(center[1]), float(center[2])),
        )

    @staticmethod
    def apply_handedness_rule(indices: np.ndarray, transform_matrix: Optional[np.ndarray] = None) -> np.ndarray:
        """
        If the transformation matrix has a negative determinant (det(M) < 0),
        reverse triangle vertex winding order (v0, v2, v1) to prevent backface culling errors.
        """
        if transform_matrix is None:
            return indices
        det = np.linalg.det(transform_matrix[:3, :3])
        if det < 0.0:
            idx_copy = indices.copy().reshape((-1, 3))
            idx_copy[:, [1, 2]] = idx_copy[:, [2, 1]]
            return idx_copy.flatten()
        return indices
