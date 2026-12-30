"""TruckCAD project and reconstruction services for GeoParametric3D."""

__version__ = "0.1.0"
PROJECT_FORMAT = "truckcad"
PROJECT_SCHEMA_VERSION = 1

from .manager import TruckCADManager

__all__ = ["TruckCADManager", "PROJECT_FORMAT", "PROJECT_SCHEMA_VERSION", "__version__"]
