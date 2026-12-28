"""GeoParametric3D streaming server package.

Keep the package initializer lightweight. Core geometry code imports
``src.server.mesh_utils`` in worker/test contexts that do not need Quart or the
HTTP application. Eagerly importing ``app`` here pulled the entire web runtime
into those paths and made otherwise independent geometry code fail to import
when only the CAD worker dependencies were installed.
"""
from __future__ import annotations

from src.server.backpressure import BackpressureController, FrameAckState
from src.server.geometry_stream import GeometryStreamServer, create_stream_server

__all__ = [
    "BackpressureController",
    "FrameAckState",
    "GeometryStreamServer",
    "create_stream_server",
    "app",
    "run_workstation",
]


def __getattr__(name: str):
    if name in {"app", "run_workstation"}:
        from src.server.app import app, run_workstation
        return app if name == "app" else run_workstation
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
