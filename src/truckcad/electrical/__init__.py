"""General-purpose electrical engineering model for TruckCAD E-Workbench.

This is a simulation/CAD model, not a certified electrical design or a live
instrument driver. All limits must be checked against component datasheets and
applicable electrical codes before real-world use.
"""
from .core import ElectricalWorkbench, ElectricalError, COMPONENT_CATALOG, BATTERY_CHEMISTRIES

__all__ = ["ElectricalWorkbench", "ElectricalError", "COMPONENT_CATALOG", "BATTERY_CHEMISTRIES"]
