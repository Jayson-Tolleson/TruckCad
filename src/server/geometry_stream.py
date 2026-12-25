"""
GeoParametric3D Binary Streaming Server.
Provides high-throughput WebSocket broadcast of 64-byte XBFHeader + contiguous Float32Array
vertex buffers, delta updates, 4x4 transform matrices, and SDF parameter payloads.
"""

import asyncio
import struct
import uuid
from typing import Any, Callable, Dict, Optional, Set, Tuple
import numpy as np
from src.core.header import XBFHeader
from src.core.protocol import (
    BinaryCommandID,
    FormatType,
    AttributeMask,
    AttributeFlag,
)
from src.server.backpressure import BackpressureController


class GeometryStreamServer:
    """
    High-performance binary WebSocket streaming engine for 3D CAD data.
    Broadcasting contiguous C-aligned Float32Array memory buffers directly to WebGL clients.
    """

    def __init__(self, backpressure: Optional[BackpressureController] = None):
        self.backpressure = backpressure or BackpressureController(max_pending_frames=2)
        self.active_sockets: Dict[str, Any] = {}
        self._broadcast_lock = asyncio.Lock()

    async def register_connection(self, websocket: Any) -> str:
        """Register a new WebSocket client session and initialize backpressure tracking."""
        client_id = str(uuid.uuid4())
        self.active_sockets[client_id] = websocket
        self.backpressure.register_client(client_id)
        return client_id

    def unregister_connection(self, client_id: str) -> None:
        """Remove client session on disconnect."""
        self.active_sockets.pop(client_id, None)
        self.backpressure.unregister_client(client_id)

    async def handle_client_message(self, client_id: str, message: Any) -> None:
        """
        Process incoming client feedback: frame-ack tokens or control messages.
        Accepts empty byte ack, binary 4-byte frame integer, or JSON telemetry.
        """
        if isinstance(message, bytes):
            if len(message) == 0:
                # Empty byte ack matches latest sent frame
                state = self.backpressure._clients.get(client_id)
                if state:
                    self.backpressure.acknowledge_frame(client_id, state.last_sent_frame)
            elif len(message) >= 4:
                # Explicit 32-bit frame ID acknowledgement
                frame_id = struct.unpack("<I", message[:4])[0]
                self.backpressure.acknowledge_frame(client_id, frame_id)
        elif isinstance(message, str):
            try:
                import json
                data = json.loads(message)
                if data.get("type") == "ack":
                    frame_id = int(data.get("frame_id", 0))
                    self.backpressure.acknowledge_frame(client_id, frame_id)
            except Exception:
                pass

    def build_full_sync_frame(
        self,
        interleaved_vertices: np.ndarray,
        indices: Optional[np.ndarray] = None,
        format_type: int = FormatType.NATIVE_XBF,
    ) -> bytes:
        """
        Construct a complete geometry frame with 64-byte XBFHeader + contiguous Float32 buffer.
        Vertex layout (32-byte stride): [Pos_XYZ (12B), Norm_XYZ (12B), UV (8B)].
        """
        if not isinstance(interleaved_vertices, np.ndarray):
            interleaved_vertices = np.ascontiguousarray(interleaved_vertices, dtype=np.float32)
        else:
            interleaved_vertices = np.ascontiguousarray(interleaved_vertices, dtype=np.float32)

        stride = 32
        vertex_bytes = interleaved_vertices.tobytes()
        vertex_count = len(vertex_bytes) // stride

        index_count = 0
        index_bytes = b""
        if indices is not None and len(indices) > 0:
            idx_arr = np.ascontiguousarray(indices, dtype=np.uint32)
            index_bytes = idx_arr.tobytes()
            index_count = len(idx_arr)

        flags = (
    AttributeFlag.POSITION
    | AttributeFlag.NORMAL
    | AttributeFlag.TEXCOORD_UV)

        if index_count > 0:
            flags |= AttributeFlag.TOPOLOGY_INDEX

        mask = AttributeMask.build_mask(flags)

        header = XBFHeader(
            format_type=format_type,
            vertex_count=vertex_count,
            index_count=index_count,
            interleaved_stride=stride,
            command_id=BinaryCommandID.FULL_SYNC,
            attribute_mask=mask,        )

        return header.pack() + vertex_bytes + index_bytes

    def build_vbo_subdata_frame(
        self,
        byte_offset: int,
        sub_data: np.ndarray,
        command_id: int = BinaryCommandID.VBO_SUBDATA,
    ) -> bytes:
        """
        Construct a dynamic partial VBO sub-data update payload.
        Header index_count field stores the destination byte offset.
        """
        raw_data = np.ascontiguousarray(sub_data, dtype=np.float32).tobytes()
        header = XBFHeader(
            format_type=FormatType.NATIVE_XBF,
            vertex_count=len(raw_data) // 4,
            index_count=byte_offset,
            interleaved_stride=4,
            command_id=command_id,
        )
        return header.pack() + raw_data

    def build_transform_frame(self, matrix_4x4: np.ndarray) -> bytes:
        """
        Construct a lightweight 4x4 model transform matrix update frame.
        Payload contains 16 float32 values (64 bytes) following the 64-byte header.
        """
        mat = np.ascontiguousarray(matrix_4x4, dtype=np.float32)
        if mat.size != 16:
            raise ValueError("Transform matrix must contain exactly 16 Float32 elements")

        header = XBFHeader(
            format_type=FormatType.NATIVE_XBF,
            vertex_count=16,
            index_count=0,
            interleaved_stride=64,
            command_id=BinaryCommandID.MATRIX_UPDATE,
        )
        return header.pack() + mat.tobytes()

    def build_sdf_quad_frame(
        self,
        bounds_min: Tuple[float, float, float],
        bounds_max: Tuple[float, float, float],
        sdf_params: bytes,
    ) -> bytes:
        """
        Construct an analytical SDF evaluation frame with bounding quad/box extents and uniform parameters.
        """
        header = XBFHeader(
            format_type=FormatType.SDF_QUAD,
            vertex_count=4,
            index_count=0,
            interleaved_stride=32,
            command_id=BinaryCommandID.FULL_SYNC,
        )
        extents_bytes = struct.pack(
            "<6f",
            bounds_min[0], bounds_min[1], bounds_min[2],
            bounds_max[0], bounds_max[1], bounds_max[2],
        )
        return header.pack() + extents_bytes + sdf_params

    async def send_frame_to_client(self, client_id: str, payload: bytes) -> bool:
        """
        Transmit binary payload to a single client honoring backpressure flow control.
        """
        ws = self.active_sockets.get(client_id)
        if not ws:
            return False

        is_ready = await self.backpressure.wait_for_ready(client_id)
        if not is_ready:
            return False

        frame_id = self.backpressure.get_next_frame_id(client_id)
        try:
            # If WebSocket implementation has send_bytes (FastAPI / Quart)
            if hasattr(ws, "send_bytes"):
                await ws.send_bytes(payload)
            elif hasattr(ws, "send"):
                await ws.send(payload)
            else:
                return False

            self.backpressure.mark_frame_sent(client_id, frame_id)
            return True
        except Exception:
            self.unregister_connection(client_id)
            return False

    async def broadcast_geometry(
        self,
        interleaved_vertices: np.ndarray,
        indices: Optional[np.ndarray] = None,
    ) -> int:
        """
        Broadcast a full geometry sync frame to all connected clients.
        Returns the count of successfully dispatched clients.
        """
        payload = self.build_full_sync_frame(interleaved_vertices, indices)
        success_count = 0
        async with self._broadcast_lock:
            client_ids = list(self.active_sockets.keys())
            for cid in client_ids:
                sent = await self.send_frame_to_client(cid, payload)
                if sent:
                    success_count += 1
        return success_count

    async def broadcast_transform(self, matrix_4x4: np.ndarray) -> int:
        """
        Broadcast 4x4 matrix update to all connected clients.
        """
        payload = self.build_transform_frame(matrix_4x4)
        success_count = 0
        async with self._broadcast_lock:
            client_ids = list(self.active_sockets.keys())
            for cid in client_ids:
                sent = await self.send_frame_to_client(cid, payload)
                if sent:
                    success_count += 1
        return success_count


def create_stream_server() -> GeometryStreamServer:
    """Factory function to instantiate configured geometry stream server."""
    bp = BackpressureController(max_pending_frames=2, timeout_seconds=0.5)
    return GeometryStreamServer(backpressure=bp)
