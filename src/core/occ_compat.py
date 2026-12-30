"""Small compatibility helpers for OpenCASCADE Python bindings.

Different cadquery-ocp/OCP builds expose C++ value-returning APIs differently.
In particular, Bnd_Box.Get() can fail to convert its internal C++ Limits value
on some builds. CornerMin()/CornerMax() return ordinary gp_Pnt wrappers and are
stable across the OCP versions supported by this project.
"""
from __future__ import annotations

import math
from typing import Any, Tuple


class OCCCompatibilityError(RuntimeError):
    """An OpenCASCADE object could not be read through the Python bindings."""


def bnd_box_limits(box: Any) -> Tuple[float, float, float, float, float, float]:
    """Return ``xmin, ymin, zmin, xmax, ymax, zmax`` without calling Bnd_Box.Get().

    ``Bnd_Box.Get()`` returns the C++ ``Bnd_Box::Limits`` value. Some pybind11
    builds cannot translate that return value into Python and raise:
    ``Unable to convert function return value ... Bnd_Box::Limits``.

    CornerMin/CornerMax avoid that conversion path entirely. The helper also
    rejects void, non-finite, or inverted boxes instead of leaking invalid
    dimensions into feature metadata.
    """
    if box is None:
        raise OCCCompatibilityError("OpenCASCADE returned no bounding box.")

    try:
        if box.IsVoid():
            raise OCCCompatibilityError("OpenCASCADE returned an empty bounding box.")
        corner_min = box.CornerMin()
        corner_max = box.CornerMax()
        values = (
            float(corner_min.X()),
            float(corner_min.Y()),
            float(corner_min.Z()),
            float(corner_max.X()),
            float(corner_max.Y()),
            float(corner_max.Z()),
        )
    except OCCCompatibilityError:
        raise
    except Exception as exc:
        raise OCCCompatibilityError(
            "Could not read OpenCASCADE bounding-box corners through CornerMin/CornerMax."
        ) from exc

    if not all(math.isfinite(value) for value in values):
        raise OCCCompatibilityError("OpenCASCADE returned non-finite bounding-box limits.")
    xmin, ymin, zmin, xmax, ymax, zmax = values
    if xmin > xmax or ymin > ymax or zmin > zmax:
        raise OCCCompatibilityError("OpenCASCADE returned inverted bounding-box limits.")
    return values
