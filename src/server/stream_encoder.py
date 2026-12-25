"""
GeoParametric3D Zero-Copy Binary Buffer Stream Encoder.
Encodes 64-byte aligned universal headers and packs 32-byte interleaved vertex payloads.
"""

from __future__ import annotations
import struct
from enum import IntEnum
from typing import Optional, Tuple
import numpy as np


class CommandID(IntEnum):
    FULL_SYNC = 0x01
    DELTA_SYNC = 0x02
    SELECTION_STATE = 0x03
    MATRIX_UPDATE = 0x04
    HEARTBEAT = 0x05
    FRAME_ACK = 0x0A


class FormatType(IntEnum):
    NATIVE_XBF = 0x00
    BREP_SOLID = 0x01
    POLYGONAL_MESH = 0x02
    SDF_QUAD = 0x03


class StreamEncoder:
    """Zero-copy binary frame packer using 64-byte universal header schema."""

    MAGIC: bytes = b"XBF_STRM"
    HEADER_STRUCT: str = "<8sIIQQII24s"
    HEADER_SIZE: int = 64
    VERTEX_STRIDE: int = 32  # [px, py, pz, nx, ny, nz, u, v] (8 floats * 4 bytes)

    @classmethod
    def encode_full_sync(
        cls,
        vertices: np.ndarray,
        indices: Optional[np.ndarray] = None,
        format_type: FormatType = FormatType.NATIVE_XBF,
    ) -> bytes:
        """
        Packs a CommandID.FULL_SYNC frame containing interleaved float32 arrays
        and optional uint32 index topologies.
        """
        vert_array = np.ascontiguousarray(vertices, dtype=np.float32)
        vert_bytes = vert_array.tobytes()
        vert_count = len(vert_bytes) // cls.VERTEX_STRIDE

        index_bytes = b""
        index_count = 0
        if indices is not None and len(indices) > 0:
            idx_array = np.ascontiguousarray(indices, dtype=np.uint32)
            index_bytes = idx_array.tobytes()
            index_count = len(idx_array)

        header = struct.pack(
            cls.HEADER_STRUCT,
            cls.MAGIC,
            int(format_type),
            0x00000008,  # Schema version 8
            vert_count,
            index_count,
            cls.VERTEX_STRIDE,
            int(CommandID.FULL_SYNC),
            b"\x00" * 24,  # Attribute mask
        )

        return header + vert_bytes + index_bytes

    @classmethod
    def encode_delta_vbo(cls, byte_offset: int, subdata: np.ndarray) -> bytes:
        """Packs a CommandID.DELTA_SYNC sub-buffer frame."""
        data_arr = np.ascontiguousarray(subdata, dtype=np.float32)
        data_bytes = data_arr.tobytes()

        header = struct.pack(
            cls.HEADER_STRUCT,
            cls.MAGIC,
            int(FormatType.NATIVE_XBF),
            0x00000008,
            len(data_bytes) // 4,
            byte_offset,
            4,
            int(CommandID.DELTA_SYNC),
            b"\x00" * 24,
        )
        return header + data_bytes

    @classmethod
    def encode_selection_state(cls, entity_id: int, is_selected: bool) -> bytes:
        """Packs lightweight selection state broadcast frame."""
        state_payload = struct.pack("<IB", entity_id, 1 if is_selected else 0)
        header = struct.pack(
            cls.HEADER_STRUCT,
            cls.MAGIC,
            int(FormatType.NATIVE_XBF),
            0x00000008,
            0,
            0,
            0,
            int(CommandID.SELECTION_STATE),
            b"\x00" * 24,
        )
        return header + state_payload
