"""
GeoParametric3D Frame Flow & Backpressure Control.
Ensures server-side geometry streaming synchronizes with client GPU render cycles
without buffering backlogs or memory exhaustion.
"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Dict, Optional, Set


@dataclass
class FrameAckState:
    """Tracks individual client frame rendering feedback and latency metrics."""
    client_id: str
    last_sent_frame: int = 0
    last_acked_frame: int = 0
    pending_acks: int = 0
    max_pending_frames: int = 2
    last_sent_time: float = 0.0
    last_ack_time: float = 0.0
    round_trip_latencies: list = field(default_factory=list)
    dropped_frames: int = 0
    is_congested: bool = False

    def record_sent(self, frame_id: int) -> None:
        """Record frame dispatched to client."""
        self.last_sent_frame = frame_id
        self.pending_acks += 1
        self.last_sent_time = time.perf_counter()
        if self.pending_acks > self.max_pending_frames:
            self.is_congested = True

    def record_ack(self, frame_id: int) -> None:
        """Process client rendering acknowledgement token."""
        now = time.perf_counter()
        self.last_acked_frame = max(self.last_acked_frame, frame_id)
        self.pending_acks = max(0, self.last_sent_frame - self.last_acked_frame)
        if self.last_sent_time > 0.0:
            rtt = (now - self.last_sent_time) * 1000.0
            self.round_trip_latencies.append(rtt)
            if len(self.round_trip_latencies) > 30:
                self.round_trip_latencies.pop(0)
        self.last_ack_time = now
        if self.pending_acks <= 1:
            self.is_congested = False

    def can_send(self) -> bool:
        """Check if client GPU can accept new frame without backpressure stall."""
        return self.pending_acks < self.max_pending_frames


class BackpressureController:
    """
    Controls stream pacing across all active WebSocket connections.
    Implements token-based frame acknowledgements and dynamic frame dropping.
    """

    def __init__(self, max_pending_frames: int = 2, timeout_seconds: float = 1.0):
        self.max_pending_frames = max_pending_frames
        self.timeout_seconds = timeout_seconds
        self._clients: Dict[str, FrameAckState] = {}
        self._frame_counters: Dict[str, int] = {}
        self._events: Dict[str, asyncio.Event] = {}
        self._lock = asyncio.Lock()

    def register_client(self, client_id: str) -> FrameAckState:
        """Register a newly connected client."""
        state = FrameAckState(
            client_id=client_id,
            max_pending_frames=self.max_pending_frames,
        )
        self._clients[client_id] = state
        self._frame_counters[client_id] = 0
        self._events[client_id] = asyncio.Event()
        self._events[client_id].set()
        return state

    def unregister_client(self, client_id: str) -> None:
        """Clean up disconnected client resources."""
        self._clients.pop(client_id, None)
        self._frame_counters.pop(client_id, None)
        self._events.pop(client_id, None)

    def get_next_frame_id(self, client_id: str) -> int:
        """Generate monotonic frame sequence identifier."""
        current = self._frame_counters.get(client_id, 0) + 1
        self._frame_counters[client_id] = current
        return current

    async def wait_for_ready(self, client_id: str) -> bool:
        """
        Pause server broadcast until client returns frame-ack or timeout occurs.
        Returns True if ready to send, False if timed out / congested.
        """
        state = self._clients.get(client_id)
        if not state:
            return False

        if state.can_send():
            return True

        event = self._events.get(client_id)
        if not event:
            return False

        event.clear()
        try:
            await asyncio.wait_for(event.wait(), timeout=self.timeout_seconds)
            return state.can_send()
        except asyncio.TimeoutError:
            state.dropped_frames += 1
            state.is_congested = True
            return False

    def acknowledge_frame(self, client_id: str, frame_id: int) -> None:
        """Record frame acknowledgement and unblock pending broadcaster tasks."""
        state = self._clients.get(client_id)
        if state:
            state.record_ack(frame_id)
            event = self._events.get(client_id)
            if event and state.can_send():
                event.set()

    def mark_frame_sent(self, client_id: str, frame_id: int) -> None:
        """Update client state when frame is written to socket."""
        state = self._clients.get(client_id)
        if state:
            state.record_sent(frame_id)
            if not state.can_send():
                event = self._events.get(client_id)
                if event:
                    event.clear()

    def get_client_stats(self, client_id: str) -> Dict[str, object]:
        """Fetch latency and transmission statistics for diagnostic telemetry."""
        state = self._clients.get(client_id)
        if not state:
            return {}
        avg_rtt = (
            sum(state.round_trip_latencies) / len(state.round_trip_latencies)
            if state.round_trip_latencies
            else 0.0
        )
        return {
            "client_id": client_id,
            "last_sent_frame": state.last_sent_frame,
            "last_acked_frame": state.last_acked_frame,
            "pending_acks": state.pending_acks,
            "dropped_frames": state.dropped_frames,
            "is_congested": state.is_congested,
            "avg_rtt_ms": round(avg_rtt, 2),
        }
