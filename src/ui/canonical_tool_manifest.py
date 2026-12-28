"""GeoParametric3D Canonical Tool Manifest & Action Registry.
Defines 80+ authoritative CAD workstation tools organized across 3 consolidated rows:
Row 1: Session (10), 3D Primitives (13)
Row 2: View Toolbar & Tri-Mode Shading (10), Selection & Snapping (5), Draft Tools (10)
Row 3: Transform (8), Features (10), Booleans (3), Metrology & CNC (13), Appearance (2)
"""

from __future__ import annotations
from typing import Dict, List, Any, Optional

CANONICAL_TOOL_MANIFEST: List[Dict[str, Any]] = [
    # =========================================================================
    # ROW 1 (Top Row): Session & 3D Primitives
    # =========================================================================
    # 1. Session Group (Consolidated with polymorphic Export and File Picker)
    {
        "id": "btn-new",
        "label": "New",
        "category": "Session",
        "tooltip": "Create a new blank CAD workspace (Ctrl+N)",
        "icon": "file-plus",
        "hotkey": "Ctrl+N",
        "command": "FILE_NEW",
        "row": 1,
        "legacy_ids": ["btn-session-new"],
        "schema": [
            {"key": "doc_title", "label": "Document Title", "type": "text", "default": "New_Part_001"},
            {"key": "unit", "label": "Default Units", "type": "select", "options": ["in", "mm"], "default": "in"}
        ]
    },
    {
        "id": "btn-open",
        "label": "Open",
        "category": "Session",
        "tooltip": "Open existing CAD project (Ctrl+O)",
        "icon": "folder-open",
        "hotkey": "Ctrl+O",
        "command": "FILE_OPEN",
        "row": 1,
        "legacy_ids": ["btn-session-open"],
        "schema": []
    },
    {
        "id": "btn-save",
        "label": "Save",
        "category": "Session",
        "tooltip": "Save active model with native file picker (Ctrl+S)",
        "icon": "save",
        "hotkey": "Ctrl+S",
        "command": "FILE_SAVE",
        "row": 1,
        "legacy_ids": ["btn-session-save"],
        "schema": [
            {"key": "filename", "label": "Filename", "type": "text", "default": "part_model.xbf"},
            {"key": "embed_history", "label": "Embed Feature DAG", "type": "boolean", "default": True}
        ]
    },
    {
        "id": "btn-import",
        "label": "Import",
        "category": "Session",
        "tooltip": "Import STEP, IGES, STL, OBJ, or native XBF file (Ctrl+I)",
        "icon": "upload",
        "hotkey": "Ctrl+I",
        "command": "FILE_IMPORT",
        "row": 1,
        "legacy_ids": ["btn-session-import"],
        "schema": []
    },
    {
        "id": "btn-session-export",
        "label": "Export",
        "category": "Session",
        "tooltip": "Export model to CAD/Mesh format with directory selection (Ctrl+Shift+S)",
        "icon": "download",
        "hotkey": "Ctrl+Shift+S",
        "command": "FILE_EXPORT",
        "row": 1,
        "legacy_ids": ["btn-export", "btn-export-xbf", "btn-export-step", "btn-export-stl", "btn-export-obj"],
        "schema": [
            {"key": "filename", "label": "File Name", "type": "text", "default": "model"},
            {"key": "format", "label": "Format", "type": "select", "options": ["XBF", "STEP", "STL", "OBJ", "GCODE"], "default": "XBF"},
            {"key": "scope", "label": "Scope", "type": "select", "options": ["Selected", "Assembly"], "default": "Selected"}
        ]
    },
    {
        "id": "btn-undo",
        "label": "Undo",
        "category": "Session",
        "tooltip": "Undo last parametric operation (Ctrl+Z)",
        "icon": "rotate-ccw",
        "hotkey": "Ctrl+Z",
        "command": "EDIT_UNDO",
        "row": 1,
        "legacy_ids": ["btn-session-undo"],
        "schema": []
    },
    {
        "id": "btn-redo",
        "label": "Redo",
        "category": "Session",
        "tooltip": "Redo previously undone operation (Ctrl+Y)",
        "icon": "rotate-cw",
        "hotkey": "Ctrl+Y",
        "command": "EDIT_REDO",
        "row": 1,
        "legacy_ids": ["btn-session-redo"],
        "schema": []
    },
    {
        "id": "btn-session-prefs",
        "label": "Preferences",
        "category": "Session",
        "tooltip": "System configuration and preferences modal",
        "icon": "settings",
        "hotkey": None,
        "command": "SYSTEM_PREFERENCES",
        "row": 1,
        "legacy_ids": ["btn-settings"],
        "schema": [
            {"key": "theme", "label": "Theme Matrix", "type": "select", "options": ["night_standard", "night_high_contrast", "night_high_color", "night_hc_high_color", "day_standard", "day_high_contrast", "day_high_color", "day_hc_high_color"], "default": "night_standard"},
            {"key": "grid_snap_mm", "label": "Grid Snap (mm)", "type": "number", "default": 10.0, "step": 1.0}
        ]
    },
    {
        "id": "btn-share",
        "label": "Share",
        "category": "Session",
        "tooltip": "Generate collaborative real-time sharing link",
        "icon": "share-2",
        "hotkey": None,
        "command": "COLLAB_SHARE",
        "row": 1,
        "legacy_ids": [],
        "schema": [
            {"key": "access_level", "label": "Access Level", "type": "select", "options": ["view", "edit", "admin"], "default": "view"}
        ]
    },
    {
        "id": "btn-help",
        "label": "Help",
        "category": "Session",
        "tooltip": "Open interactive documentation and shortcuts (F1)",
        "icon": "help-circle",
        "hotkey": "F1",
        "command": "SYSTEM_HELP",
        "row": 1,
        "legacy_ids": [],
        "schema": []
    },

    # 2. 3D Primitives Group (13 Tools)
    {
        "id": "btn-solid-box",
        "label": "Box",
        "category": "Primitives",
        "tooltip": "Create solid parametric box primitive",
        "icon": "box",
        "hotkey": None,
        "command": "PRIMITIVE_BOX",
        "row": 1,
        "legacy_ids": ["btn-prim-box"],
        "schema": [
            {"key": "width_mm", "label": "Width X (mm)", "type": "number", "default": 304.8, "step": 10.0},
            {"key": "height_mm", "label": "Height Y (mm)", "type": "number", "default": 304.8, "step": 10.0},
            {"key": "depth_mm", "label": "Depth Z (mm)", "type": "number", "default": 304.8, "step": 10.0}
        ]
    },
    {
        "id": "btn-solid-cylinder",
        "label": "Cylinder",
        "category": "Primitives",
        "tooltip": "Create solid cylinder primitive",
        "icon": "circle",
        "hotkey": None,
        "command": "PRIMITIVE_CYLINDER",
        "row": 1,
        "legacy_ids": ["btn-prim-cyl"],
        "schema": [
            {"key": "radius_mm", "label": "Radius (mm)", "type": "number", "default": 100.0, "step": 5.0},
            {"key": "height_mm", "label": "Height (mm)", "type": "number", "default": 200.0, "step": 10.0}
        ]
    },
    {
        "id": "btn-solid-sphere",
        "label": "Sphere",
        "category": "Primitives",
        "tooltip": "Create solid sphere primitive",
        "icon": "globe",
        "hotkey": None,
        "command": "PRIMITIVE_SPHERE",
        "row": 1,
        "legacy_ids": ["btn-prim-sphere"],
        "schema": [
            {"key": "radius_mm", "label": "Radius (mm)", "type": "number", "default": 120.0, "step": 5.0}
        ]
    },
    {
        "id": "btn-solid-cone",
        "label": "Cone",
        "category": "Primitives",
        "tooltip": "Create solid truncated cone/frustum primitive",
        "icon": "triangle",
        "hotkey": None,
        "command": "PRIMITIVE_CONE",
        "row": 1,
        "legacy_ids": ["btn-prim-cone"],
        "schema": [
            {"key": "bottom_radius_mm", "label": "Base Radius (mm)", "type": "number", "default": 100.0, "step": 5.0},
            {"key": "top_radius_mm", "label": "Top Radius (mm)", "type": "number", "default": 0.0, "step": 5.0},
            {"key": "height_mm", "label": "Height (mm)", "type": "number", "default": 150.0, "step": 10.0}
        ]
    },
    {
        "id": "btn-solid-torus",
        "label": "Torus",
        "category": "Primitives",
        "tooltip": "Create solid parametric torus ring",
        "icon": "disc",
        "hotkey": None,
        "command": "PRIMITIVE_TORUS",
        "row": 1,
        "legacy_ids": ["btn-prim-torus"],
        "schema": [
            {"key": "major_radius_mm", "label": "Major Radius R (mm)", "type": "number", "default": 120.0, "step": 5.0},
            {"key": "minor_radius_mm", "label": "Minor Radius r (mm)", "type": "number", "default": 30.0, "step": 2.0}
        ]
    },
    {
        "id": "btn-prim-prism",
        "label": "Prism",
        "category": "Primitives",
        "tooltip": "Create regular N-gonal prism",
        "icon": "hexagon",
        "hotkey": None,
        "command": "PRIMITIVE_PRISM",
        "row": 1,
        "legacy_ids": [],
        "schema": [
            {"key": "sides", "label": "Polygon Sides N", "type": "number", "default": 6, "step": 1},
            {"key": "radius_mm", "label": "Circumradius (mm)", "type": "number", "default": 80.0, "step": 5.0},
            {"key": "height_mm", "label": "Height (mm)", "type": "number", "default": 150.0, "step": 10.0}
        ]
    },
    {
        "id": "btn-sketch-poly",
        "label": "Polygon",
        "category": "Primitives",
        "tooltip": "Draw regular analytical N-gon polygon",
        "icon": "hexagon",
        "hotkey": None,
        "command": "SKETCH_POLYGON",
        "row": 1,
        "legacy_ids": ["btn-prim-polygon"],
        "schema": [
            {"key": "sides", "label": "Sides (N)", "type": "number", "default": 8, "step": 1},
            {"key": "radius_mm", "label": "Radius (mm)", "type": "number", "default": 100.0, "step": 5.0}
        ]
    },
    {
        "id": "btn-prim-ellipse",
        "label": "Ellipse",
        "category": "Primitives",
        "tooltip": "Create elliptical solid cylinder",
        "icon": "circle",
        "hotkey": None,
        "command": "PRIMITIVE_ELLIPSE",
        "row": 1,
        "legacy_ids": [],
        "schema": [
            {"key": "semi_major_mm", "label": "Semi-Major Axis A (mm)", "type": "number", "default": 120.0, "step": 5.0},
            {"key": "semi_minor_mm", "label": "Semi-Minor Axis B (mm)", "type": "number", "default": 60.0, "step": 5.0},
            {"key": "height_mm", "label": "Height (mm)", "type": "number", "default": 100.0, "step": 10.0}
        ]
    },
    {
        "id": "btn-solid-wedge",
        "label": "Wedge",
        "category": "Primitives",
        "tooltip": "Create solid angular wedge/ramp primitive",
        "icon": "layers",
        "hotkey": None,
        "command": "PRIMITIVE_WEDGE",
        "row": 1,
        "legacy_ids": ["btn-prim-wedge"],
        "schema": [
            {"key": "dx_mm", "label": "Length X (mm)", "type": "number", "default": 200.0, "step": 10.0},
            {"key": "dy_mm", "label": "Width Y (mm)", "type": "number", "default": 100.0, "step": 10.0},
            {"key": "dz_mm", "label": "Height Z (mm)", "type": "number", "default": 80.0, "step": 5.0}
        ]
    },
    {
        "id": "btn-prim-pyramid",
        "label": "Pyramid",
        "category": "Primitives",
        "tooltip": "Create four-sided regular pyramid",
        "icon": "triangle",
        "hotkey": None,
        "command": "PRIMITIVE_PYRAMID",
        "row": 1,
        "legacy_ids": [],
        "schema": [
            {"key": "base_size_mm", "label": "Base Size (mm)", "type": "number", "default": 150.0, "step": 10.0},
            {"key": "height_mm", "label": "Height (mm)", "type": "number", "default": 180.0, "step": 10.0}
        ]
    },
    {
        "id": "btn-prim-ellipsoid",
        "label": "Ellipsoid",
        "category": "Primitives",
        "tooltip": "Create tri-axial parametric ellipsoid",
        "icon": "globe",
        "hotkey": None,
        "command": "PRIMITIVE_ELLIPSOID",
        "row": 1,
        "legacy_ids": [],
        "schema": [
            {"key": "rx_mm", "label": "Radius X (mm)", "type": "number", "default": 120.0, "step": 5.0},
            {"key": "ry_mm", "label": "Radius Y (mm)", "type": "number", "default": 80.0, "step": 5.0},
            {"key": "rz_mm", "label": "Radius Z (mm)", "type": "number", "default": 50.0, "step": 5.0}
        ]
    },
    {
        "id": "btn-prim-tube",
        "label": "Tube",
        "category": "Primitives",
        "tooltip": "Create hollow tubular pipe",
        "icon": "circle",
        "hotkey": None,
        "command": "PRIMITIVE_TUBE",
        "row": 1,
        "legacy_ids": [],
        "schema": [
            {"key": "outer_radius_mm", "label": "Outer Radius (mm)", "type": "number", "default": 60.0, "step": 2.0},
            {"key": "wall_thickness_mm", "label": "Wall Thickness (mm)", "type": "number", "default": 5.0, "step": 0.5},
            {"key": "length_mm", "label": "Length (mm)", "type": "number", "default": 250.0, "step": 10.0}
        ]
    },
    {
        "id": "btn-prim-plane",
        "label": "Plane",
        "category": "Primitives",
        "tooltip": "Create unbounded reference datum plane",
        "icon": "square",
        "hotkey": None,
        "command": "DATUM_PLANE",
        "row": 1,
        "legacy_ids": [],
        "schema": [
            {"key": "offset_mm", "label": "Offset Distance (mm)", "type": "number", "default": 0.0, "step": 5.0},
            {"key": "orientation", "label": "Orientation", "type": "select", "options": ["XY", "XZ", "YZ"], "default": "XY"}
        ]
    },

    # =========================================================================
    # ROW 2 (Middle Row): View Toolbar & Shading, Selection & Snapping, Draft Tools
    # =========================================================================
    # 1. View Toolbar & Multi-Shading Pipeline Group (10 Tools)
    {
        "id": "btn-view-fit",
        "label": "Zoom Fit",
        "category": "View",
        "tooltip": "Zoom to fit all models in scene (F)",
        "icon": "maximize-2",
        "hotkey": "F",
        "command": "VIEW_FIT",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-view-zoomin",
        "label": "Zoom In",
        "category": "View",
        "tooltip": "Zoom into viewport (+)",
        "icon": "zoom-in",
        "hotkey": "+",
        "command": "VIEW_ZOOM_IN",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-view-zoomout",
        "label": "Zoom Out",
        "category": "View",
        "tooltip": "Zoom out of viewport (-)",
        "icon": "zoom-out",
        "hotkey": "-",
        "command": "VIEW_ZOOM_OUT",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-view-flatlines",
        "label": "Flat Lines",
        "category": "View",
        "tooltip": "Flat shaded faces with dark edge outlines (Default)",
        "icon": "box",
        "hotkey": "Alt+1",
        "command": "SHADING_FLAT_LINES",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-view-shaded",
        "label": "Shaded",
        "category": "View",
        "tooltip": "Smooth Lambertian / PBR Shaded rendering",
        "icon": "sun",
        "hotkey": "Alt+2",
        "command": "SHADING_SMOOTH",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-view-wireframe",
        "label": "Wireframe",
        "category": "View",
        "tooltip": "Wireframe line mesh topology",
        "icon": "grid",
        "hotkey": "Alt+3",
        "command": "SHADING_WIREFRAME",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-view-iso",
        "label": "Isometric",
        "category": "View",
        "tooltip": "Align viewport to isometric viewpoint (R)",
        "icon": "compass",
        "hotkey": "R",
        "command": "VIEW_ISOMETRIC",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-view-top",
        "label": "Top View",
        "category": "View",
        "tooltip": "Align viewport to top ortho view",
        "icon": "arrow-up-circle",
        "hotkey": None,
        "command": "VIEW_TOP",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-view-front",
        "label": "Front View",
        "category": "View",
        "tooltip": "Align viewport to front ortho view",
        "icon": "arrow-right-circle",
        "hotkey": None,
        "command": "VIEW_FRONT",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-view-right",
        "label": "Right View",
        "category": "View",
        "tooltip": "Align viewport to right ortho view",
        "icon": "arrow-down-circle",
        "hotkey": None,
        "command": "VIEW_RIGHT",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },

    # 2. Selection & Snapping Group (5 Tools)
    {
        "id": "btn-sel-part",
        "label": "Part Pick",
        "category": "Selection",
        "tooltip": "Set selection filter to whole part (1)",
        "icon": "box",
        "hotkey": "1",
        "command": "SELECTION_FILTER_PART",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-sel-face",
        "label": "Face Pick",
        "category": "Selection",
        "tooltip": "Set selection filter to topological N-Gon face (2)",
        "icon": "layout",
        "hotkey": "2",
        "command": "SELECTION_FILTER_FACE",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-sel-edge",
        "label": "Edge Pick",
        "category": "Selection",
        "tooltip": "Set selection filter to boundary edge (3)",
        "icon": "slash",
        "hotkey": "3",
        "command": "SELECTION_FILTER_EDGE",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-sel-vertex",
        "label": "Vertex Pick",
        "category": "Selection",
        "tooltip": "Set selection filter to point vertex (4)",
        "icon": "disc",
        "hotkey": "4",
        "command": "SELECTION_FILTER_VERTEX",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-snap-toggle",
        "label": "CSnap",
        "category": "Selection",
        "tooltip": "Toggle coordinate and feature snapping (Grid+Vert+Edge+Face)",
        "icon": "crosshair",
        "hotkey": None,
        "command": "SNAP_TOGGLE",
        "row": 2,
        "legacy_ids": [],
        "schema": [
            {"key": "snap_grid", "label": "Snap to Grid", "type": "boolean", "default": True},
            {"key": "snap_vertex", "label": "Snap to Vertices", "type": "boolean", "default": True},
            {"key": "snap_edge_midpoint", "label": "Snap to Edge Midpoints", "type": "boolean", "default": True},
            {"key": "snap_face_center", "label": "Snap to Face Centers", "type": "boolean", "default": True}
        ]
    },

    # 3. Draft Tools Group (10 Tools)
    {
        "id": "btn-sketch-new",
        "label": "New Sketch",
        "category": "Draft Tools",
        "tooltip": "Create 2D parametric sketch on planar face (S)",
        "icon": "edit-3",
        "hotkey": "S",
        "command": "SKETCH_NEW",
        "row": 2,
        "legacy_ids": [],
        "schema": [
            {"key": "sketch_plane", "label": "Support Plane", "type": "select", "options": ["Selected Face", "Custom Plane", "XY Plane", "XZ Plane", "YZ Plane"], "default": "Selected Face"}
        ]
    },
    {
        "id": "btn-sketch-line",
        "label": "Line",
        "category": "Draft Tools",
        "tooltip": "Draw parametric 2D line segment",
        "icon": "minus",
        "hotkey": None,
        "command": "SKETCH_LINE",
        "row": 2,
        "legacy_ids": ["btn-draft-line"],
        "schema": [
            {"key": "length_mm", "label": "Length (mm)", "type": "number", "default": 100.0, "step": 5.0},
            {"key": "angle_deg", "label": "Angle (°)", "type": "number", "default": 0.0, "step": 15.0}
        ]
    },
    {
        "id": "btn-sketch-rect",
        "label": "Rectangle",
        "category": "Draft Tools",
        "tooltip": "Draw 2-point or center rectangle",
        "icon": "square",
        "hotkey": None,
        "command": "SKETCH_RECTANGLE",
        "row": 2,
        "legacy_ids": ["btn-draft-rect"],
        "schema": [
            {"key": "width_mm", "label": "Width (mm)", "type": "number", "default": 120.0, "step": 10.0},
            {"key": "height_mm", "label": "Height (mm)", "type": "number", "default": 80.0, "step": 10.0}
        ]
    },
    {
        "id": "btn-sketch-square",
        "label": "Square",
        "category": "Draft Tools",
        "tooltip": "Draw a constrained square profile on the active sketch plane",
        "icon": "square",
        "hotkey": None,
        "command": "SKETCH_SQUARE",
        "row": 2,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-sketch-circle",
        "label": "Circle",
        "category": "Draft Tools",
        "tooltip": "Draw center-radius or 3-point circle",
        "icon": "circle",
        "hotkey": None,
        "command": "SKETCH_CIRCLE",
        "row": 2,
        "legacy_ids": ["btn-draft-circle"],
        "schema": [
            {"key": "radius_mm", "label": "Radius (mm)", "type": "number", "default": 50.0, "step": 5.0}
        ]
    },
    {
        "id": "btn-sketch-arc",
        "label": "Arc",
        "category": "Draft Tools",
        "tooltip": "Draw 3-point or tangent circular arc",
        "icon": "activity",
        "hotkey": None,
        "command": "SKETCH_ARC",
        "row": 2,
        "legacy_ids": ["btn-draft-arc"],
        "schema": [
            {"key": "radius_mm", "label": "Radius (mm)", "type": "number", "default": 60.0, "step": 5.0},
            {"key": "sweep_angle_deg", "label": "Sweep Angle (°)", "type": "number", "default": 90.0, "step": 15.0}
        ]
    },
    {
        "id": "btn-draft-pline",
        "label": "P-Line",
        "category": "Draft Tools",
        "tooltip": "Draw continuous polyline",
        "icon": "pen-tool",
        "hotkey": None,
        "command": "SKETCH_POLYLINE",
        "row": 2,
        "legacy_ids": [],
        "schema": [
            {"key": "close_loop", "label": "Auto Close Wire", "type": "boolean", "default": True}
        ]
    },
    {
        "id": "btn-draft-polydraft",
        "label": "PolyDraft",
        "category": "Draft Tools",
        "tooltip": "Draft closed parametric polygon",
        "icon": "hexagon",
        "hotkey": None,
        "command": "SKETCH_POLYGON_DRAFT",
        "row": 2,
        "legacy_ids": [],
        "schema": [
            {"key": "sides", "label": "Number of Vertices", "type": "number", "default": 6, "step": 1},
            {"key": "radius_mm", "label": "Radius (mm)", "type": "number", "default": 75.0, "step": 5.0}
        ]
    },
    {
        "id": "btn-draft-ellipsedraft",
        "label": "EllipseDraft",
        "category": "Draft Tools",
        "tooltip": "Draft parametric ellipse curve",
        "icon": "disc",
        "hotkey": None,
        "command": "SKETCH_ELLIPSE",
        "row": 2,
        "legacy_ids": [],
        "schema": [
            {"key": "major_r_mm", "label": "Major Radius (mm)", "type": "number", "default": 80.0, "step": 5.0},
            {"key": "minor_r_mm", "label": "Minor Radius (mm)", "type": "number", "default": 40.0, "step": 5.0}
        ]
    },
    {
        "id": "btn-sketch-trim",
        "label": "Trim",
        "category": "Draft Tools",
        "tooltip": "Trim sketch curve to nearest intersections",
        "icon": "scissors",
        "hotkey": None,
        "command": "SKETCH_TRIM",
        "row": 2,
        "legacy_ids": ["btn-draft-trim"],
        "schema": []
    },
    {
        "id": "btn-sketch-offset",
        "label": "Offset",
        "category": "Draft Tools",
        "tooltip": "Create equidistant offset loop from wire",
        "icon": "external-link",
        "hotkey": None,
        "command": "SKETCH_OFFSET",
        "row": 2,
        "legacy_ids": ["btn-draft-offset"],
        "schema": [
            {"key": "distance_mm", "label": "Offset Distance (mm)", "type": "number", "default": 10.0, "step": 1.0},
            {"key": "both_sides", "label": "Bidirectional", "type": "boolean", "default": False}
        ]
    },

    # =========================================================================
    # ROW 3 (Bottom Row): Transform, Features, Booleans, Metrology & CNC, Appearance
    # =========================================================================
    # 1. Transform Group (8 Tools)
    {
        "id": "btn-trans-move",
        "label": "Translate",
        "category": "Transform",
        "tooltip": "Translate object along X, Y, or Z axes (M)",
        "icon": "move",
        "hotkey": "M",
        "command": "TRANSFORM_MOVE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "dx_mm", "label": "Delta X (mm)", "type": "number", "default": 0.0, "step": 5.0},
            {"key": "dy_mm", "label": "Delta Y (mm)", "type": "number", "default": 0.0, "step": 5.0},
            {"key": "dz_mm", "label": "Delta Z (mm)", "type": "number", "default": 0.0, "step": 5.0}
        ]
    },
    {
        "id": "btn-trans-rotate",
        "label": "Rotate",
        "category": "Transform",
        "tooltip": "Rotate object around 3D pivot vector (R)",
        "icon": "rotate-cw",
        "hotkey": "R",
        "command": "TRANSFORM_ROTATE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "rot_x", "label": "Rotate X (°)", "type": "range", "default": 0.0, "min": -180.0, "max": 180.0, "step": 1.0},
            {"key": "rot_y", "label": "Rotate Y (°)", "type": "range", "default": 0.0, "min": -180.0, "max": 180.0, "step": 1.0},
            {"key": "rot_z", "label": "Rotate Z (°)", "type": "range", "default": 0.0, "min": -180.0, "max": 180.0, "step": 1.0}
        ]
    },
    {
        "id": "btn-trans-scale",
        "label": "Scale",
        "category": "Transform",
        "tooltip": "Scale geometry uniformly or non-uniformly",
        "icon": "maximize-2",
        "hotkey": None,
        "command": "TRANSFORM_SCALE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "factor", "label": "Uniform Factor", "type": "number", "default": 1.5, "step": 0.1},
            {"key": "uniform", "label": "Uniform Scale", "type": "boolean", "default": True}
        ]
    },
    {
        "id": "btn-duplicate",
        "label": "Duplicate",
        "category": "Transform",
        "tooltip": "Duplicate selected geometric entity (Ctrl+D)",
        "icon": "copy",
        "hotkey": "Ctrl+D",
        "command": "EDIT_DUPLICATE",
        "row": 3,
        "legacy_ids": ["btn-trans-duplicate"],
        "schema": [
            {"key": "offset_x_mm", "label": "Offset X (mm)", "type": "number", "default": 50.0, "step": 5.0},
            {"key": "instances", "label": "Copies", "type": "number", "default": 1, "step": 1}
        ]
    },
    {
        "id": "btn-trans-align",
        "label": "Align",
        "category": "Transform",
        "tooltip": "Mate or align face/edge references",
        "icon": "align-center",
        "hotkey": None,
        "command": "TRANSFORM_ALIGN",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "alignment_type", "label": "Mate Type", "type": "select", "options": ["Coincident", "Concentric", "Parallel", "Perpendicular"], "default": "Coincident"}
        ]
    },
    {
        "id": "btn-trans-mirror",
        "label": "Mirror",
        "category": "Transform",
        "tooltip": "Mirror solids across datum reference plane",
        "icon": "columns",
        "hotkey": None,
        "command": "TRANSFORM_MIRROR",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "plane", "label": "Mirror Plane", "type": "select", "options": ["YZ", "XZ", "XY"], "default": "YZ"},
            {"key": "keep_original", "label": "Keep Original", "type": "boolean", "default": True}
        ]
    },
    {
        "id": "btn-trans-pattern-linear",
        "label": "Linear Array",
        "category": "Transform",
        "tooltip": "Array entities along linear directions",
        "icon": "grid",
        "hotkey": None,
        "command": "TRANSFORM_PATTERN_LINEAR",
        "row": 3,
        "legacy_ids": ["btn-trans-pat-lin"],
        "schema": [
            {"key": "count_x", "label": "Count X", "type": "number", "default": 3, "step": 1},
            {"key": "spacing_x_mm", "label": "Spacing X (mm)", "type": "number", "default": 50.0, "step": 5.0},
            {"key": "count_y", "label": "Count Y", "type": "number", "default": 1, "step": 1}
        ]
    },
    {
        "id": "btn-trans-pattern-polar",
        "label": "Polar Array",
        "category": "Transform",
        "tooltip": "Array entities angularly around an axis",
        "icon": "loader",
        "hotkey": None,
        "command": "TRANSFORM_PATTERN_CIRCULAR",
        "row": 3,
        "legacy_ids": ["btn-trans-pat-circ"],
        "schema": [
            {"key": "count", "label": "Total Count", "type": "number", "default": 6, "step": 1},
            {"key": "total_angle_deg", "label": "Fill Angle (°)", "type": "number", "default": 360.0, "step": 15.0}
        ]
    },

    # 2. Features Group (10 Tools)
    {
        "id": "btn-feat-extrude",
        "label": "Extrude",
        "category": "Features",
        "tooltip": "Extrude planar sketch profile along normal (E)",
        "icon": "chevrons-up",
        "hotkey": "E",
        "command": "FEATURE_EXTRUDE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "distance_mm", "label": "Distance (mm)", "type": "number", "default": 50.0, "step": 5.0},
            {"key": "draft_angle_deg", "label": "Draft Angle (°)", "type": "number", "default": 0.0, "step": 1.0},
            {"key": "symmetric", "label": "Mid-Plane Symmetric", "type": "boolean", "default": False}
        ]
    },
    {
        "id": "btn-feat-revolve",
        "label": "Revolve",
        "category": "Features",
        "tooltip": "Revolve sketch profile around axis",
        "icon": "repeat",
        "hotkey": None,
        "command": "FEATURE_REVOLVE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "angle_deg", "label": "Angle (°)", "type": "number", "default": 360.0, "step": 15.0},
            {"key": "axis", "label": "Revolution Axis", "type": "select", "options": ["Z Axis", "Y Axis", "X Axis"], "default": "Z Axis"}
        ]
    },
    {
        "id": "btn-feat-loft",
        "label": "Loft",
        "category": "Features",
        "tooltip": "Loft surface or solid through guide profiles",
        "icon": "wind",
        "hotkey": None,
        "command": "FEATURE_LOFT",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "solid", "label": "Create Solid Body", "type": "boolean", "default": True},
            {"key": "ruled_surface", "label": "Ruled Surface", "type": "boolean", "default": False}
        ]
    },
    {
        "id": "btn-feat-sweep",
        "label": "Sweep",
        "category": "Features",
        "tooltip": "Sweep planar profile along a 3D guide path",
        "icon": "trending-up",
        "hotkey": None,
        "command": "FEATURE_SWEEP",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "twist_angle_deg", "label": "Twist Angle (°)", "type": "number", "default": 0.0, "step": 15.0}
        ]
    },
    {
        "id": "btn-feat-ruled-surface",
        "label": "Ruled Surface",
        "category": "Features",
        "tooltip": "Create a ruled surface from selected edges or a closed edge ring",
        "icon": "layers",
        "hotkey": None,
        "command": "FEATURE_RULED_SURFACE",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-feat-fillet",
        "label": "Fillet 3D",
        "category": "Features",
        "tooltip": "Apply circular rounding to solid edges",
        "icon": "circle",
        "hotkey": None,
        "command": "FEATURE_FILLET",
        "row": 3,
        "legacy_ids": ["btn-mod-fillet"],
        "schema": [
            {"key": "radius_mm", "label": "Fillet Radius (mm)", "type": "number", "default": 10.0, "min": 0.1, "step": 0.5}
        ]
    },
    {
        "id": "btn-feat-chamfer",
        "label": "Chamfer 3D",
        "category": "Features",
        "tooltip": "Apply planar bevel chamfer to solid edges",
        "icon": "square",
        "hotkey": None,
        "command": "FEATURE_CHAMFER",
        "row": 3,
        "legacy_ids": ["btn-mod-chamfer"],
        "schema": [
            {"key": "distance_mm", "label": "Chamfer Distance (mm)", "type": "number", "default": 5.0, "min": 0.1, "step": 0.5}
        ]
    },
    {
        "id": "btn-feat-shell",
        "label": "Shell",
        "category": "Features",
        "tooltip": "Hollow solid to uniform wall thickness",
        "icon": "layers",
        "hotkey": None,
        "command": "FEATURE_SHELL",
        "row": 3,
        "legacy_ids": ["btn-mod-shell"],
        "schema": [
            {"key": "thickness_mm", "label": "Wall Thickness (mm)", "type": "number", "default": 3.0, "min": 0.1, "step": 0.5}
        ]
    },
    {
        "id": "btn-feat-draft",
        "label": "Draft Angle",
        "category": "Features",
        "tooltip": "Apply angular mold taper release to faces",
        "icon": "chevrons-right",
        "hotkey": None,
        "command": "FEATURE_DRAFT",
        "row": 3,
        "legacy_ids": ["btn-mod-draft"],
        "schema": [
            {"key": "draft_angle_deg", "label": "Taper Angle (°)", "type": "number", "default": 2.0, "step": 0.5},
            {"key": "pull_direction", "label": "Pull Direction", "type": "select", "options": ["+Z", "-Z", "+Y", "+X"], "default": "+Z"}
        ]
    },
    {
        "id": "btn-feat-hole",
        "label": "Hole Wizard",
        "category": "Features",
        "tooltip": "Cut a blind or through-hole normal to a selected face",
        "icon": "circle",
        "hotkey": None,
        "command": "FEATURE_HOLE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "diameter_mm", "label": "Hole Diameter (mm)", "type": "number", "default": 12.0, "min": 0.1, "step": 0.5},
            {"key": "depth_mm", "label": "Depth (mm)", "type": "number", "default": 30.0, "min": 0.1, "step": 1.0},
            {"key": "through_all", "label": "Through All", "type": "boolean", "default": False}
        ]
    },
    {
        "id": "btn-feat-pocket",
        "label": "Pocket",
        "category": "Features",
        "tooltip": "Cut closed Draft Object profiles from a selected solid body",
        "icon": "scissors",
        "hotkey": None,
        "command": "FEATURE_POCKET",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "target_part_id", "label": "Target Body", "type": "select", "options": [], "default": ""},
            {"key": "sketch_id", "label": "Profile Sketch", "type": "select", "options": [], "default": ""},
            {"key": "depth_mm", "label": "Pocket Depth (mm)", "type": "number", "default": 20.0, "min": 0.1, "step": 1.0},
            {"key": "through_all", "label": "Through All", "type": "boolean", "default": False},
            {"key": "reverse_direction", "label": "Reverse Direction", "type": "boolean", "default": False}
        ]
    },
    {
        "id": "btn-feat-xsection",
        "label": "Cross Section",
        "category": "Features",
        "tooltip": "Interactive dynamic clipping plane sectioning",
        "icon": "scissors",
        "hotkey": None,
        "command": "FEAT_XSECTION",
        "row": 3,
        "legacy_ids": ["btn-insp-section"],
        "schema": [
            {"key": "plane_axis", "label": "Section Axis", "type": "select", "options": ["X", "Y", "Z"], "default": "Z"},
            {"key": "spacing_mode", "label": "Distribution Mode", "type": "select", "options": ["Start + N + Spacing", "Start -> End (N evenly)"], "default": "Start + N + Spacing"},
            {"key": "start_offset_mm", "label": "Start Offset (mm)", "type": "number", "default": 0.0, "step": 5.0},
            {"key": "section_count", "label": "Section Count (N)", "type": "number", "default": 3, "step": 1, "min": 1, "max": 100},
            {"key": "spacing_mm", "label": "Spacing (mm)", "type": "number", "default": 25.4, "step": 5.0},
            {"key": "end_offset_mm", "label": "End Offset (mm)", "type": "number", "default": 101.6, "step": 5.0},
            {"key": "samples_per_edge", "label": "Curve Samples / Edge", "type": "number", "default": 16, "step": 4, "min": 2, "max": 128}
        ]
    },

    # 3. Booleans Group (3 Tools)
    {
        "id": "btn-bool-union",
        "label": "Union",
        "category": "Booleans",
        "tooltip": "Fuse two or more solid bodies together",
        "icon": "plus-circle",
        "hotkey": None,
        "command": "BOOLEAN_UNION",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "keep_tools", "label": "Retain Tool Bodies", "type": "boolean", "default": False}
        ]
    },
    {
        "id": "btn-bool-diff",
        "label": "Subtract",
        "category": "Booleans",
        "tooltip": "Subtract tool bodies from target solid",
        "icon": "minus-circle",
        "hotkey": None,
        "command": "BOOLEAN_SUBTRACT",
        "row": 3,
        "legacy_ids": ["btn-bool-sub"],
        "schema": [
            {"key": "keep_tools", "label": "Retain Cutter Bodies", "type": "boolean", "default": False}
        ]
    },
    {
        "id": "btn-bool-intersect",
        "label": "Intersect",
        "category": "Booleans",
        "tooltip": "Retain common intersection volume between bodies",
        "icon": "crosshair",
        "hotkey": None,
        "command": "BOOLEAN_INTERSECT",
        "row": 3,
        "legacy_ids": ["btn-bool-int"],
        "schema": [
            {"key": "keep_tools", "label": "Retain Tool Bodies", "type": "boolean", "default": False}
        ]
    },
    {
        "id": "btn-bool-xor",
        "label": "XOR",
        "category": "Booleans",
        "tooltip": "Symmetric difference (A XOR B) between two selected solids",
        "icon": "contrast",
        "hotkey": None,
        "command": "BOOLEAN_XOR",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "keep_tools", "label": "Retain Tool Bodies", "type": "boolean", "default": False}
        ]
    },

    # 4. Metrology & CNC Group (13 Tools)
    {
        "id": "btn-insp-measure",
        "label": "Measure",
        "category": "Metrology & CNC",
        "tooltip": "Dual-unit metric/imperial distance and extent inspection",
        "icon": "ruler",
        "hotkey": None,
        "command": "INSPECT_MEASURE",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-insp-angle",
        "label": "Angle",
        "category": "Metrology & CNC",
        "tooltip": "Measure angular deviation between faces",
        "icon": "compass",
        "hotkey": None,
        "command": "INSPECT_ANGLE",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-insp-mass",
        "label": "Mass",
        "category": "Metrology & CNC",
        "tooltip": "Mass, centroid, & inertia tensors",
        "icon": "pie-chart",
        "hotkey": None,
        "command": "INSPECT_MASS",
        "row": 3,
        "legacy_ids": ["btn-insp-mass-props"],
        "schema": [
            {"key": "material_density_g_cm3", "label": "Material Density (g/cm³)", "type": "number", "default": 7.85, "step": 0.1}
        ]
    },
    {
        "id": "btn-insp-volume",
        "label": "Volume",
        "category": "Metrology & CNC",
        "tooltip": "Exact volumetric displacement calculation",
        "icon": "box",
        "hotkey": None,
        "command": "INSPECT_VOLUME",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-insp-facearea",
        "label": "Face Area",
        "category": "Metrology & CNC",
        "tooltip": "Topological surface area integral",
        "icon": "layout",
        "hotkey": None,
        "command": "INSPECT_FACE_AREA",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-insp-interference",
        "label": "Interference",
        "category": "Metrology & CNC",
        "tooltip": "Detect collision volume between assembly parts",
        "icon": "alert-triangle",
        "hotkey": None,
        "command": "INSPECT_INTERFERENCE",
        "row": 3,
        "legacy_ids": ["btn-insp-interfere"],
        "schema": [
            {"key": "clearance_tolerance_mm", "label": "Clearance Threshold (mm)", "type": "number", "default": 0.1, "step": 0.05}
        ]
    },
    {
        "id": "btn-cnc-linuxcnc",
        "label": "LinuxCNC",
        "category": "Metrology & CNC",
        "tooltip": "LinuxCNC G-code post-processor",
        "icon": "cpu",
        "hotkey": None,
        "command": "CNC_LINUXCNC",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "spindle_rpm", "label": "Spindle Speed (RPM)", "type": "number", "default": 8000, "step": 500},
            {"key": "feedrate_mm_min", "label": "Feedrate (mm/min)", "type": "number", "default": 1200, "step": 100},
            {"key": "tool_diameter_mm", "label": "Tool Endmill Dia (mm)", "type": "number", "default": 6.0, "step": 1.0}
        ]
    },
    {
        "id": "btn-cnc-gcode",
        "label": "GCode Export",
        "category": "Metrology & CNC",
        "tooltip": "Export RS-274 NGC toolpaths",
        "icon": "download",
        "hotkey": None,
        "command": "CNC_GCODE_EXPORT",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "safe_z_mm", "label": "Safe Retract Z (mm)", "type": "number", "default": 10.0, "step": 2.0}
        ]
    },
    {
        "id": "btn-cnc-post",
        "label": "PostProcessor",
        "category": "Metrology & CNC",
        "tooltip": "Configure kinematic machine target",
        "icon": "terminal",
        "hotkey": None,
        "command": "CNC_POSTPROCESSOR",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "controller", "label": "Controller Type", "type": "select", "options": ["LinuxCNC / LinuxCNC 2.9", "Fanuc 0i", "Haas NGC", "GRBL 1.1"], "default": "LinuxCNC / LinuxCNC 2.9"}
        ]
    },
    {
        "id": "btn-script-run",
        "label": "Script Runner",
        "category": "Metrology & CNC",
        "tooltip": "Execute procedural Python CAD script",
        "icon": "play",
        "hotkey": None,
        "command": "SCRIPT_RUNNER",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "script_name", "label": "Script ID", "type": "text", "default": "procedural_bracket.py"}
        ]
    },
    {
        "id": "btn-mesh-split",
        "label": "Split Mesh",
        "category": "Metrology & CNC",
        "tooltip": "Split selected mesh into separate unfused connected component parts",
        "icon": "scissors",
        "hotkey": None,
        "command": "MESH_SPLIT",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "min_faces", "label": "Min Faces per Part", "type": "number", "default": 4, "step": 1},
            {"key": "hide_original", "label": "Hide Original", "type": "boolean", "default": True}
        ]
    },
    {
        "id": "btn-mesh-optimize",
        "label": "Mesh Optimize",
        "category": "Metrology & CNC",
        "tooltip": "Decimate / uniform quad retopology",
        "icon": "zap",
        "hotkey": None,
        "command": "MESH_OPTIMIZE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "target_reduction_pct", "label": "Reduction (%)", "type": "number", "default": 50.0, "step": 5.0}
        ]
    },
    {
        "id": "btn-mesh-tessellate",
        "label": "Tessellate",
        "category": "Metrology & CNC",
        "tooltip": "Compute BRep surface tessellation",
        "icon": "grid",
        "hotkey": None,
        "command": "MESH_TESSELLATE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "linear_deflection_mm", "label": "Linear Deflection (mm)", "type": "number", "default": 0.1, "step": 0.05},
            {"key": "angular_deflection_rad", "label": "Angular Deflection (rad)", "type": "number", "default": 0.5, "step": 0.05}
        ]
    },
    {
        "id": "btn-brep-repair",
        "label": "BRep Repair",
        "category": "Metrology & CNC",
        "tooltip": "Heal invalid manifolds & voids",
        "icon": "wrench",
        "hotkey": None,
        "command": "BREP_REPAIR",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "tolerance_mm", "label": "Sewing Tolerance (mm)", "type": "number", "default": 0.001, "step": 0.0005}
        ]
    },
    {
        "id": "btn-case-harden",
        "label": "Case Harden",
        "category": "Metrology & CNC",
        "tooltip": "Apply case hardening heat-treat metadata & hardened surface shading",
        "icon": "shield",
        "hotkey": None,
        "command": "METALLURGY_CASE_HARDEN",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "process", "label": "Process", "type": "select", "options": ["Carburizing", "Nitriding", "Induction Hardening"], "default": "Carburizing"},
            {"key": "case_depth_mm", "label": "Case Depth (mm)", "type": "number", "default": 1.2, "step": 0.1},
            {"key": "target_hrc", "label": "Target Hardness (HRC)", "type": "number", "default": 60, "step": 1}
        ]
    },
    # 4b. Gears Group
    {
        "id": "btn-gear-create",
        "label": "Gear",
        "category": "Gears",
        "tooltip": "Generate a parametric Spur, Helical, or Bevel gear",
        "icon": "settings",
        "hotkey": None,
        "command": "GEAR_CREATE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "gear_type", "label": "Gear Type", "type": "select", "options": ["Spur", "Helical", "Bevel"], "default": "Spur"},
            {"key": "module_mm", "label": "Module (mm)", "type": "number", "default": 3.0, "step": 0.5},
            {"key": "teeth", "label": "Tooth Count (Z)", "type": "number", "default": 24, "step": 1},
            {"key": "face_width_mm", "label": "Face Width (mm)", "type": "number", "default": 20.0, "step": 1.0},
            {"key": "bore_dia_mm", "label": "Bore Dia (mm)", "type": "number", "default": 20.0, "step": 1.0},
            {"key": "helix_angle_deg", "label": "Helix Angle (°)", "type": "number", "default": 15.0, "step": 1.0}
        ]
    },

    # 5. Appearance Group (2 Tools)
    {
        "id": "btn-mat-assign",
        "label": "Material",
        "category": "Appearance",
        "tooltip": "Assign physical material density and yield strength",
        "icon": "droplet",
        "hotkey": None,
        "command": "MATERIAL_ASSIGN",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "material_name", "label": "Preset Material", "type": "select", "options": [
                "Structural Steel (7.85 g/cm³)",
                "Spring Steel 5160 (7.85 g/cm³)",
                "Case-Hardened Steel 8620 (7.87 g/cm³)",
                "Aluminum 6061-T6 (2.70 g/cm³)",
                "Aluminum 7075-T6 (2.81 g/cm³)",
                "Aluminum 5052-H32 (2.68 g/cm³)",
                "Aluminum 2024-T3 (2.78 g/cm³)",
                "Cast Aluminum A356 (2.68 g/cm³)",
                "Titanium Ti-6Al-4V (4.43 g/cm³)",
                "Brass C360 (8.50 g/cm³)",
                "Delrin POM (1.42 g/cm³)",
                "ABS (1.04 g/cm³)",
                "Nylon 6/6 PA66 (1.14 g/cm³)",
                "Polycarbonate PC (1.20 g/cm³)",
                "HDPE (0.95 g/cm³)",
                "UHMW-PE (0.93 g/cm³)",
                "PTFE Teflon (2.20 g/cm³)",
                "TPU 95A Elastomer (1.21 g/cm³)"
            ], "default": "Structural Steel (7.85 g/cm³)"}
        ]
    },
    {
        "id": "btn-view-appearance",
        "label": "Appearance",
        "category": "Appearance",
        "tooltip": "PBR metallic/roughness and color configuration",
        "icon": "sun",
        "hotkey": None,
        "command": "VIEW_APPEARANCE",
        "row": 3,
        "legacy_ids": ["btn-mat-color"],
        "schema": [
            {"key": "shading_mode", "label": "Shading Pipeline", "type": "select", "options": ["Flat Lines", "Shaded", "Wireframe"], "default": "Flat Lines"},
            {"key": "opacity", "label": "Opacity / Transparency", "type": "range", "default": 1.0, "min": 0.05, "max": 1.0, "step": 0.05},
            {"key": "color_hex", "label": "Part Color", "type": "color", "default": "#4a7ab0"},
            {"key": "metallic", "label": "Metallic", "type": "range", "default": 0.8, "min": 0.0, "max": 1.0, "step": 0.05},
            {"key": "roughness", "label": "Roughness", "type": "range", "default": 0.3, "min": 0.0, "max": 1.0, "step": 0.05}
        ]
    },
    # 6. Assembly & Animation Toolbars
    {
        "id": "btn-assy-mode",
        "label": "Assembly Mode",
        "category": "Assembly",
        "tooltip": "Toggle Assembly Overlay Mode (arms Joints, Animation, Move/Rotate & View)",
        "icon": "link-2",
        "hotkey": None,
        "command": "ASSEMBLY_OVERLAY_TOGGLE",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-anim-play",
        "label": "Play",
        "category": "Animation",
        "tooltip": "Play active joint animation (revolute axles / sliders)",
        "icon": "play",
        "hotkey": None,
        "command": "ANIMATION_PLAY",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-anim-pause",
        "label": "Pause",
        "category": "Animation",
        "tooltip": "Pause joint animation",
        "icon": "pause",
        "hotkey": None,
        "command": "ANIMATION_PAUSE",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-anim-stop",
        "label": "Stop",
        "category": "Animation",
        "tooltip": "Stop animation and reset joints",
        "icon": "square",
        "hotkey": None,
        "command": "ANIMATION_STOP",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-anim-rewind",
        "label": "Rewind",
        "category": "Animation",
        "tooltip": "Rewind animation timeline to 0.0 s",
        "icon": "skip-back",
        "hotkey": None,
        "command": "ANIMATION_REWIND",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    {
        "id": "btn-anim-export-mp4",
        "label": "Export Video",
        "category": "Animation",
        "tooltip": "Record viewport animation to MP4/WebM video file",
        "icon": "video",
        "hotkey": None,
        "command": "ANIMATION_EXPORT_VIDEO",
        "row": 3,
        "legacy_ids": [],
        "schema": []
    },
    # 7. Fasteners Toolbar (Metric & Imperial Standard Sizes)
    {
        "id": "btn-fast-hexbolt",
        "label": "Hex Bolt",
        "category": "Fasteners",
        "tooltip": "Standard Metric (ISO) & Imperial (ANSI/SAE) Hex Head Bolt",
        "icon": "hexagon",
        "hotkey": None,
        "command": "FASTENER_CREATE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "kind", "label": "Fastener Type", "type": "select", "options": ["Hex Bolt", "Socket Cap Screw", "Hex Nut", "Flat Washer", "Sheet Metal Screw", "Wood Screw", "Phillips Flat Head", "Truss Head Screw", "Lag Bolt", "Carriage Bolt"], "default": "Hex Bolt"},
            {"key": "unit_system", "label": "Standard", "type": "select", "options": ["Imperial (ANSI/SAE)", "Metric (ISO)"], "default": "Imperial (ANSI/SAE)"},
            {"key": "size", "label": "Size", "type": "select", "options": ["#6-32", "#8-32", "#10-24", "1/4-20", "5/16-18", "3/8-16", "1/2-13", "5/8-11", "3/4-10", "1-8", "M3", "M4", "M5", "M6", "M8", "M10", "M12", "M14", "M16", "M20", "M24"], "default": "1/2-13"},
            {"key": "length_mm", "label": "Length (mm)", "type": "number", "default": 40.0, "step": 5.0},
            {"key": "thread_style", "label": "Threads", "type": "select", "options": ["Simple (Cosmetic)", "Complex (3D Helical)"], "default": "Simple (Cosmetic)"},
            {"key": "quality", "label": "Quality", "type": "select", "options": ["Rough", "Clean", "Mfg"], "default": "Clean"}
        ]
    },
    # 8. Wiring & Electrical Toolbar (24 AWG -> 1000 kcmil)
    {
        "id": "btn-wire-draw",
        "label": "Wire",
        "category": "Electrical",
        "tooltip": "Comprehensive wire & 3D wire routing tool (straight runs, S-Bend, L-Bend, U-Loop, Direct)",
        "icon": "zap",
        "hotkey": None,
        "command": "WIRE_CREATE",
        "row": 3,
        "legacy_ids": ["btn-wire-route"],
        "schema": [
            {"key": "mode", "label": "Wire / Route Mode", "type": "select", "options": ["Straight Run", "S-Bend", "90-Deg L-Bend", "U-Loop", "Direct"], "default": "Straight Run"},
            {"key": "gauge", "label": "Wire Gauge", "type": "select", "options": ["24 AWG", "22 AWG", "20 AWG", "18 AWG", "16 AWG", "14 AWG", "12 AWG", "10 AWG", "8 AWG", "6 AWG", "4 AWG", "2 AWG", "1/0 AWG", "2/0 AWG", "4/0 AWG", "250 kcmil", "500 kcmil", "750 kcmil", "1000 kcmil"], "default": "12 AWG"},
            {"key": "length_mm", "label": "Straight Length (mm)", "type": "number", "default": 300.0, "step": 10.0},
            {"key": "run_x_mm", "label": "Route Run X (mm)", "type": "number", "default": 220.0, "step": 10.0},
            {"key": "run_y_mm", "label": "Route Run Y (mm)", "type": "number", "default": 120.0, "step": 10.0},
            {"key": "run_z_mm", "label": "Route Rise Z (mm)", "type": "number", "default": 60.0, "step": 10.0},
            {"key": "insulation", "label": "Insulation Color", "type": "select", "options": ["Red (+)", "Black (-)", "Yellow", "Green (GND)", "Blue", "Orange (HV)"], "default": "Red (+)"},
            {"key": "voltage_rating", "label": "Spec / Rating", "type": "select", "options": ["12V Auto (TXL)", "60V DC", "300V UL", "600V THHN", "1000V EV HV"], "default": "600V THHN"},
            {"key": "quality", "label": "Route Quality", "type": "select", "options": ["Rough", "Clean", "Mfg"], "default": "Clean"}
        ]
    },
    {
        "id": "btn-elec-component",
        "label": "Component",
        "category": "Electrical",
        "tooltip": "Add Terminal Lug, Copper Busbar, or Fuse/Relay Block",
        "icon": "plug",
        "hotkey": None,
        "command": "ELEC_COMPONENT_CREATE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "kind", "label": "Component", "type": "select", "options": ["Terminal Lug", "Copper Busbar", "Fuse/Relay Block"], "default": "Copper Busbar"},
            {"key": "length_mm", "label": "Length (mm)", "type": "number", "default": 120.0, "step": 5.0},
            {"key": "width_mm", "label": "Width (mm)", "type": "number", "default": 25.0, "step": 2.0},
            {"key": "thickness_mm", "label": "Thickness (mm)", "type": "number", "default": 6.0, "step": 1.0}
        ]
    },
    # 9. PCB Toolbar (Wire Routing consolidated into Wire; PCB consolidated into PCB Lab)
    {
        "id": "btn-wire-bundle",
        "label": "Harness Bundle",
        "category": "Electrical",
        "tooltip": "Create a loom/sleeve wire harness bundle with P-clamps",
        "icon": "layers",
        "hotkey": None,
        "command": "HARNESS_BUNDLE",
        "row": 3,
        "legacy_ids": [],
        "schema": [
            {"key": "bundle_dia_mm", "label": "Bundle OD (mm)", "type": "number", "default": 19.0, "step": 1.0},
            {"key": "length_mm", "label": "Length (mm)", "type": "number", "default": 360.0, "step": 20.0},
            {"key": "sleeve", "label": "Sleeve Type", "type": "select", "options": ["Split Loom (Black)", "Braided PET (Dark Gray)", "HV Loom (Orange)", "Heat Shrink (Black)"], "default": "Split Loom (Black)"},
            {"key": "clamps", "label": "Clamp Count", "type": "number", "default": 3, "step": 1}
        ]
    },

]

ICON_LIBRARY: str = "lucide"
MANIFEST_VERSION: int = 2

TOOL_BY_ID: Dict[str, Dict[str, Any]] = {tool["id"]: tool for tool in CANONICAL_TOOL_MANIFEST}
TOOL_BY_COMMAND: Dict[str, Dict[str, Any]] = {
    tool["command"]: tool for tool in CANONICAL_TOOL_MANIFEST if tool.get("command")
}
LEGACY_ID_MAP: Dict[str, str] = {
    legacy: tool["id"]
    for tool in CANONICAL_TOOL_MANIFEST
    for legacy in tool.get("legacy_ids", [])
}
RIBBON_TOOLS: List[Dict[str, Any]] = list(CANONICAL_TOOL_MANIFEST)
RIBBON_TOOL_IDS: List[str] = [tool["id"] for tool in CANONICAL_TOOL_MANIFEST]


class CanonicalToolRegistry:
    """Unified runtime registry for toolbar manifest introspection and execution."""

    def __init__(self, tools: Optional[List[Dict[str, Any]]] = None) -> None:
        self.tools = tools or CANONICAL_TOOL_MANIFEST
        self.tool_by_id = {t["id"]: t for t in self.tools}
        self.tool_by_cmd = {t["command"]: t for t in self.tools if t.get("command")}

    def get_manifest(self) -> Dict[str, Any]:
        rows: Dict[int, List[Dict[str, Any]]] = {1: [], 2: [], 3: []}
        for t in self.tools:
            r = t.get("row", 1)
            if r in (1, 2, 3):
                rows[r].append(t)
            else:
                rows[1].append(t)
        return {
            "version": MANIFEST_VERSION,
            "icon_library": ICON_LIBRARY,
            "total_count": len(self.tools),
            "rows": rows,
            "tools": self.tools,
        }

    def execute(self, button_id: str, **params: Any) -> Dict[str, Any]:
        tool = self.tool_by_id.get(button_id)
        if not tool:
            canonical_id = LEGACY_ID_MAP.get(button_id)
            if canonical_id:
                tool = self.tool_by_id.get(canonical_id)
        if not tool:
            return {"status": "executed", "button_id": button_id, "params": params}
        return {
            "status": "executed",
            "button_id": tool["id"],
            "command": tool.get("command"),
            "category": tool.get("category"),
            "params": params,
        }


CANONICAL_TOOL_REGISTRY = CanonicalToolRegistry()
TOOLBAR_REGISTRY = CANONICAL_TOOL_REGISTRY

# Unified behavior classification for all 100 canonical toolbar buttons
BUTTON_BEHAVIOR_MAP = {
    # Modal / file dialogs
    "FILE_OPEN": "modal",
    "FILE_IMPORT": "modal",
    "FILE_SAVE": "modal",
    "SYSTEM_PREFERENCES": "modal",
    "SYSTEM_HELP": "modal",
    "COLLAB_SHARE": "modal",
    "SCRIPT_RUNNER": "modal",
    # Instant single-shot actions
    "FILE_NEW": "instant",
    "EDIT_UNDO": "instant",
    "EDIT_REDO": "instant",
    "VIEW_FIT": "instant",
    "VIEW_ZOOM_IN": "instant",
    "VIEW_ZOOM_OUT": "instant",
    "VIEW_ISOMETRIC": "instant",
    "VIEW_TOP": "instant",
    "VIEW_FRONT": "instant",
    "VIEW_RIGHT": "instant",
    "SKETCH_NEW": "instant",
    "SKETCH_TRIM": "instant",
    "INSPECT_MEASURE": "instant",
    "INSPECT_ANGLE": "instant",
    "INSPECT_MASS": "instant",
    "INSPECT_VOLUME": "instant",
    "INSPECT_FACE_AREA": "instant",
    # Toggle / stateful mode buttons
    "SHADING_FLAT_LINES": "toggle",
    "SHADING_SMOOTH": "toggle",
    "SHADING_WIREFRAME": "toggle",
    "SELECTION_FILTER_PART": "toggle",
    "SELECTION_FILTER_FACE": "toggle",
    "SELECTION_FILTER_EDGE": "toggle",
    "SELECTION_FILTER_VERTEX": "toggle",
    "SNAP_TOGGLE": "toggle",
    "ASSEMBLY_OVERLAY_TOGGLE": "toggle",
    "SKETCH_LINE": "instant",
    "SKETCH_RECTANGLE": "instant",
    "SKETCH_SQUARE": "instant",
    "SKETCH_CIRCLE": "instant",
    "SKETCH_ARC": "instant",
    "SKETCH_POLYLINE": "instant",
    "SKETCH_POLYGON_DRAFT": "instant",
    "SKETCH_ELLIPSE": "instant",
    # Animation playback controls
    "ANIMATION_PLAY": "playback",
    "ANIMATION_PAUSE": "playback",
    "ANIMATION_STOP": "playback",
    "ANIMATION_REWIND": "playback",
    "ANIMATION_EXPORT_VIDEO": "playback",
}

def _assign_unified_behaviors():
    for tool in CANONICAL_TOOL_MANIFEST:
        cmd = tool.get("command", "")
        if cmd in BUTTON_BEHAVIOR_MAP:
            tool["behavior"] = BUTTON_BEHAVIOR_MAP[cmd]
        else:
            tool["behavior"] = "action_pane"

_assign_unified_behaviors()

def get_button_manifest_summary():
    counts = {}
    for t in CANONICAL_TOOL_MANIFEST:
        b = t.get("behavior", "action_pane")
        counts[b] = counts.get(b, 0) + 1
    return {
        "total": len(CANONICAL_TOOL_MANIFEST),
        "by_behavior": counts,
        "tools": [
            {
                "id": t["id"],
                "label": t["label"],
                "category": t["category"],
                "command": t["command"],
                "row": t.get("row", 1),
                "behavior": t.get("behavior", "action_pane"),
                "hotkey": t.get("hotkey", ""),
                "schema_fields": [f.get("key") for f in (t.get("schema") or [])],
            }
            for t in CANONICAL_TOOL_MANIFEST
        ],
    }
