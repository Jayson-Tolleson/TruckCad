"""
GeoParametric3D 64-Byte Universal Magic Header
Section 2: Universal 64-Byte Magic Header & Binary Wire Protocol.
"""
from __future__ import annotations
import struct
from typing import Dict, Any, Optional, Union

XBF_SIGNATURE: bytes = b"XBF_STRM"
XBF_HEADER_SIZE: int = 64
XBF_HEADER_STRUCT: str = "<8sIIQQII24s"
XBF_DEFAULT_SCHEMA_VERSION: int = 8
XBF_DEFAULT_STRIDE: int = 32


class XBFHeader:
    """
    64-Byte Binary Header Definition
    0x00 - 0x07: char[8]   magic_signature ("XBF_STRM")
    0x08 - 0x0B: uint32    format_type (0x00=Native, 0x01=STEP, 0x02=Mesh, 0x03=SDF)
    0x0C - 0x0F: uint32    schema_version (0x00000008)
    0x10 - 0x17: uint64    vertex_count
    0x18 - 0x1F: uint64    index_count
    0x20 - 0x23: uint32    interleaved_stride (32 bytes default)
    0x24 - 0x27: uint32    command_id (0x01=Full Sync, 0x02=VBO SubData, 0x03=Matrix, 0x04=Delete)
    0x28 - 0x3F: uint8[24] attribute_mask / reserved flags
    """
    __slots__ = (
        "signature",
        "format_type",
        "schema_version",
        "vertex_count",
        "index_count",
        "interleaved_stride",
        "command_id",
        "attribute_mask",
    )

    def __init__(
        self,
        format_type: int = 0,
        schema_version: int = XBF_DEFAULT_SCHEMA_VERSION,
        vertex_count: int = 0,
        index_count: int = 0,
        interleaved_stride: int = XBF_DEFAULT_STRIDE,
        command_id: int = 1,
        attribute_mask: Union[bytes, bytearray, int] = b"\x00" * 24,
        signature: bytes = XBF_SIGNATURE,
    ) -> None:
        self.signature = signature[:8].ljust(8, b"\x00")
        self.format_type = int(format_type)
        self.schema_version = int(schema_version)
        self.vertex_count = int(vertex_count)
        self.index_count = int(index_count)
        self.interleaved_stride = int(interleaved_stride)
        self.command_id = int(command_id)
        if isinstance(attribute_mask, int):
            from src.core.protocol import AttributeMask
            self.attribute_mask = AttributeMask.build_mask(attribute_mask)
        elif isinstance(attribute_mask, (bytes, bytearray)):
            self.attribute_mask = bytes(attribute_mask).ljust(24, b"\x00")[:24]
        else:
            self.attribute_mask = b"\x00" * 24

    def pack(self) -> bytes:
        """Pack the header into exactly 64 contiguous bytes."""
        hdr = struct.pack(
            XBF_HEADER_STRUCT,
            self.signature,
            self.format_type,
            self.schema_version,
            self.vertex_count,
            self.index_count,
            self.interleaved_stride,
            self.command_id,
            self.attribute_mask,
        )
        if len(hdr) != XBF_HEADER_SIZE:
            raise ValueError(f"Packed header must be exactly {XBF_HEADER_SIZE} bytes, got {len(hdr)}")
        return hdr

    @classmethod
    def unpack(cls, data: Union[bytes, bytearray, memoryview]) -> "XBFHeader":
        """Unpack and validate a 64-byte binary header."""
        if len(data) < XBF_HEADER_SIZE:
            raise ValueError(f"Buffer too short for XBFHeader: expected at least {XBF_HEADER_SIZE} bytes, got {len(data)}")
        
        raw_data = bytes(data[:XBF_HEADER_SIZE])
        (
            sig,
            format_type,
            schema_ver,
            v_count,
            i_count,
            stride,
            cmd_id,
            attr_mask,
        ) = struct.unpack(XBF_HEADER_STRUCT, raw_data)

        sig_clean = sig.split(b"\x00")[0]
        if sig_clean != XBF_SIGNATURE and sig != XBF_SIGNATURE:
            raise ValueError(f"Invalid XBF signature: expected {XBF_SIGNATURE!r}, got {sig!r}")

        return cls(
            format_type=format_type,
            schema_version=schema_ver,
            vertex_count=v_count,
            index_count=i_count,
            interleaved_stride=stride,
            command_id=cmd_id,
            attribute_mask=attr_mask,
            signature=sig,
        )

    def to_dict(self) -> Dict[str, Any]:
        """Serialize header fields to a dictionary."""
        return {
            "signature": self.signature.decode("latin1", errors="ignore").strip("\x00"),
            "format_type": self.format_type,
            "schema_version": self.schema_version,
            "vertex_count": self.vertex_count,
            "index_count": self.index_count,
            "interleaved_stride": self.interleaved_stride,
            "command_id": self.command_id,
            "attribute_mask_hex": self.attribute_mask.hex(),
        }

    def __repr__(self) -> str:
        return (
            f"XBFHeader(format_type={self.format_type}, schema_ver={self.schema_version}, "
            f"vertices={self.vertex_count}, indices={self.index_count}, "
            f"stride={self.interleaved_stride}, cmd={self.command_id})"
        )
