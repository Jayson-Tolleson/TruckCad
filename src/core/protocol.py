"""
GeoParametric3D Binary Wire Protocol Definitions & Constants
Section 2: Binary Framing Protocol, Enums, and Interleaved Layout Map.
"""
import enum
from typing import Dict, Any, List, Tuple


class FormatType(enum.IntEnum):
    """Format Type Identifiers for XBF Ingestion and Output Serialization."""
    NATIVE_XBF = 0x00         # Direct contiguous memory map (.xbf)
    BREP_SOLID_STEP = 0x01    # B-Rep Solid (.step, .stp, .iges via OpenCASCADE)
    BREP_SOLID = 0x01         # Alias for B-Rep Solid
    TRIANGULATED_MESH = 0x02  # Standard Triangulated Mesh (.stl, .ply, .obj via Trimesh)
    POLYGONAL_MESH = 0x02     # Alias for Polygonal Mesh
    SDF_QUAD = 0x03           # Analytical SDF N-Gon / CSG procedural quad


class BinaryCommandID(enum.IntEnum):
    """Binary Wire Protocol Command Identifiers."""
    FULL_SYNC = 0x01      # Full mesh instantiation & buffer reallocation
    VBO_SUBDATA = 0x02    # Partial VBO sub-update (gl.bufferSubData)
    VBO_SUB_DATA = 0x02   # Alias for VBO sub-update
    MATRIX_UPDATE = 0x03  # Transform matrix 4x4 broadcast
    TRANSFORM_UPDATE = 0x03 # Alias for Transform update
    DELETE = 0x04         # Remove geometry entity from client scene
    CAMERA_UPDATE = 0x05  # View/Projection synchronization
    HEARTBEAT = 0x06      # Keep-alive frame
    FRAME_ACK = 0x0A      # Client backpressure token


CommandID = BinaryCommandID


class AttributeFlag(enum.IntFlag):
    """Per-Vertex Attribute Mask Flags for Bitfield Mapping."""
    NONE = 0
    POSITION = 1 << 0       # Bit 0: XYZ Position (3 x Float32 = 12 Bytes)
    NORMAL = 1 << 1         # Bit 1: Normal XYZ (3 x Float32 = 12 Bytes)
    TEXCOORD_UV = 1 << 2    # Bit 2: UV Coordinates (2 x Float32 = 8 Bytes)
    COLOR_SCALAR = 1 << 3   # Bit 3: RGBA or Curvature/Scalar Data
    FACE_ID = 1 << 4        # Bit 4: B-Rep Topological Face Identifier
    TANGENT = 1 << 5        # Bit 5: Tangent Vectors
    TOPOLOGY_INDEX = 1 << 6 # Bit 6: Indexed Geometry Swap Available


AttributeBit = AttributeFlag


class AttributeMask:
    """Helper class for building and parsing 24-byte attribute masks."""
    POSITION = AttributeFlag.POSITION
    NORMAL = AttributeFlag.NORMAL
    TEXCOORD_UV = AttributeFlag.TEXCOORD_UV
    UV = AttributeFlag.TEXCOORD_UV
    COLOR_SCALAR = AttributeFlag.COLOR_SCALAR
    FACE_ID = AttributeFlag.FACE_ID
    TANGENT = AttributeFlag.TANGENT
    TOPOLOGY_INDEX = AttributeFlag.TOPOLOGY_INDEX

    def __init__(self, mask_bytes: bytes = b"\x00" * 24) -> None:
        self._mask = bytearray(mask_bytes.ljust(24, b"\x00")[:24])

    def set_bit(self, flag: AttributeFlag, enabled: bool = True) -> None:
        current_flags = int.from_bytes(self._mask[:4], byteorder="little", signed=False)
        if enabled:
            current_flags |= int(flag)
        else:
            current_flags &= ~int(flag)
        self._mask[:4] = current_flags.to_bytes(4, byteorder="little", signed=False)

    def to_bytes(self) -> bytes:
        return bytes(self._mask)

    @staticmethod
    def build_mask(flags: int, extra_bytes: bytes = b"\x00" * 20) -> bytes:
        """Pack a 32-bit flag int into a 24-byte aligned attribute mask."""
        flag_bytes = int(flags).to_bytes(4, byteorder="little", signed=False)
        return (flag_bytes + extra_bytes).ljust(24, b"\x00")[:24]

    @staticmethod
    def parse_flags(mask_bytes: bytes) -> int:
        """Extract the primary 32-bit flags from the 24-byte mask."""
        if len(mask_bytes) < 4:
            return 0
        return int.from_bytes(mask_bytes[:4], byteorder="little", signed=False)

    @staticmethod
    def default_cad_mask() -> bytes:
        """Standard Position + Normal + UV attribute mask."""
        flags = AttributeFlag.POSITION | AttributeFlag.NORMAL | AttributeFlag.TEXCOORD_UV
        return AttributeMask.build_mask(flags)


# Interleaved Vertex Layout Specification (32-Byte Default Stride)
VERTEX_STRIDE_BYTES: int = 32

# Byte offsets within a 32-byte vertex record
OFFSET_POSITION: int = 0    # Float32 x 3 [0x00 .. 0x0B] (12 Bytes)
OFFSET_NORMAL: int = 12     # Float32 x 3 [0x0C .. 0x17] (12 Bytes)
OFFSET_UV: int = 24         # Float32 x 2 [0x18 .. 0x1F] (8 Bytes)

SIZE_POSITION: int = 12
SIZE_NORMAL: int = 12
SIZE_UV: int = 8

# WebGL / C-Memory Alignment Constraint
BYTE_ALIGNMENT: int = 4
QUAD_WORD_ALIGNMENT: int = 16
