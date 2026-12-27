"""CadQuery envelope geometry for generic EV prismatic cells and modules.

Dimensions are user-supplied envelope dimensions. Geometry is for CAD layout
and packaging studies, not cell internals, crashworthiness or thermal validation.
"""
from __future__ import annotations


def build_prismatic_cell(width_mm=174.0, depth_mm=54.0, height_mm=207.0,
                         lid_mm=3.0, terminal_diameter_mm=12.0,
                         terminal_height_mm=8.0, terminal_spacing_mm=120.0,
                         vent_diameter_mm=8.0):
    import cadquery as cq
    dims = [width_mm, depth_mm, height_mm, lid_mm, terminal_diameter_mm, terminal_height_mm]
    if any(float(v) <= 0 for v in dims):
        raise ValueError("Cell envelope dimensions must be positive")
    if lid_mm >= height_mm:
        raise ValueError("Lid thickness must be smaller than cell height")
    case = cq.Workplane("XY").box(width_mm, depth_mm, height_mm - lid_mm, centered=(True, True, False))
    lid = cq.Workplane("XY").workplane(offset=height_mm-lid_mm).box(width_mm, depth_mm, lid_mm, centered=(True, True, False))
    cell = case.union(lid)
    # Terminals are envelope cylinders; positive/negative polarity is represented
    # by separate named assembly children, not inferred from visual appearance.
    xoff = float(terminal_spacing_mm) / 2.0
    posts = []
    for name, x in (("Terminal_Positive", -xoff), ("Terminal_Negative", xoff)):
        post = cq.Workplane("XY").workplane(offset=height_mm).center(x, 0).circle(terminal_diameter_mm/2).extrude(terminal_height_mm)
        posts.append((name, post))
    if vent_diameter_mm > 0:
        vent = cq.Workplane("XY").workplane(offset=height_mm).center(0, 0).circle(vent_diameter_mm/2).extrude(1.0)
        cell = cell.union(vent)
    assembly = cq.Assembly(name="Generic_Prismatic_Cell")
    assembly.add(cell, name="Cell_Case_Lid")
    for name, shape in posts:
        assembly.add(shape, name=name)
    return assembly


def build_prismatic_module(count=4, width_mm=174.0, depth_mm=54.0, height_mm=207.0,
                           gap_mm=3.0, terminal_diameter_mm=12.0,
                           terminal_height_mm=8.0, terminal_spacing_mm=120.0):
    import cadquery as cq
    count = int(count)
    if not 1 <= count <= 48:
        raise ValueError("Module cell count must be between 1 and 48")
    if gap_mm < 0:
        raise ValueError("Cell gap cannot be negative")
    cell = build_prismatic_cell(width_mm, depth_mm, height_mm,
                                terminal_diameter_mm=terminal_diameter_mm,
                                terminal_height_mm=terminal_height_mm,
                                terminal_spacing_mm=terminal_spacing_mm)
    pitch = width_mm + gap_mm
    assembly = cq.Assembly(name=f"Prismatic_Module_{count}S_Envelope")
    for i in range(count):
        assembly.add(cell, name=f"Cell_{i+1:02d}", loc=cq.Location(cq.Vector(i*pitch, 0, 0)))
    # Outer tray is an envelope only, with clearance around the cell array.
    tray = cq.Workplane("XY").box(count*width_mm+(count+1)*gap_mm,
                                    depth_mm+2*gap_mm, 2.0,
                                    centered=(False, True, False))
    assembly.add(tray, name="Module_Base_Envelope", loc=cq.Location(cq.Vector(-gap_mm, 0, -2.0)))
    return assembly
