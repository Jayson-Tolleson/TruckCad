"""Universal GeoParametric3D component library.

Supplier adapters are deliberately isolated from the electrical simulator and
CAD geometry worker. The first increment provides a persistent local catalog,
normalized records, asset provenance, and supplier capability reporting.
"""
from .repository import ComponentRepository

__all__ = ["ComponentRepository"]
