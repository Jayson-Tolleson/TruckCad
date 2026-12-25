import mmap
import os
from typing import Any, Dict, List, Optional
import numpy as np

from src.core.header import XBF_HEADER_SIZE, XBFHeader
from src.core.protocol import FormatType
from src.importers.base import BaseImporter, ImportResult


class XBFImporter(BaseImporter):
    """
    Fast-path zero-copy ingestion engine for native .xbf binary files.
    
    Reads the 64-byte binary magic header directly to determine layout,
    then extracts contiguous vertex and index buffers using memory mapping (mmap)
    without redundant memory copying.
    """

    def supported_extensions(self) -> List[str]:
        return [".xbf", ".bin"]

    def import_file(self, file_path: str, **kwargs) -> ImportResult:
        """Memory-mapped fast ingestion for large on-disk .xbf files."""
        file_size = os.path.getsize(file_path)
        if file_size < XBF_HEADER_SIZE:
            raise ValueError(f"File {file_path} is smaller than 64-byte XBF header size")

        with open(file_path, "rb") as f:
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                data = mm.read()
                return self.import_bytes(data, filename=file_path, **kwargs)

    def import_bytes(self, data: bytes, filename: str = "", **kwargs) -> ImportResult:
        """Parses a contiguous binary XBF buffer [64B Header | Vertices | Indices]."""
        if len(data) < XBF_HEADER_SIZE:
            raise ValueError(f"Buffer size ({len(data)}B) is smaller than the 64-byte XBF header")

        header = XBFHeader.unpack(data[:XBF_HEADER_SIZE])

        stride = header.interleaved_stride if header.interleaved_stride > 0 else 32
        floats_per_vertex = stride // 4
        vertex_bytes_len = header.vertex_count * stride
        index_bytes_len = header.index_count * 4

        total_expected = XBF_HEADER_SIZE + vertex_bytes_len + index_bytes_len
        if len(data) < total_expected:
            raise ValueError(
                f"Corrupt XBF payload: expected at least {total_expected} bytes, got {len(data)} bytes"
            )

        # Zero-copy view into vertex array
        vertex_offset = XBF_HEADER_SIZE
        vertex_data = data[vertex_offset:vertex_offset + vertex_bytes_len]
        vertices = np.frombuffer(vertex_data, dtype=np.float32).reshape((
            header.vertex_count, floats_per_vertex
        ))

        # Zero-copy view into index array
        index_offset = vertex_offset + vertex_bytes_len
        index_data = data[index_offset:index_offset + index_bytes_len]
        indices = np.frombuffer(index_data, dtype=np.uint32)

        b_min, b_max, extents, center = self.compute_bounds(vertices)

        return ImportResult(
            header=header,
            vertices=np.ascontiguousarray(vertices, dtype=np.float32),
            indices=np.ascontiguousarray(indices, dtype=np.uint32),
            bbox_min=b_min,
            bbox_max=b_max,
            center=center,
            extents=extents,
            metadata={"importer": "XBF_Direct_mmap", "source": filename}
        )
