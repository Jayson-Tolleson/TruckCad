"""
GeoParametric3D Main Desktop & Viewport Window Container.
Manages sliding drawer states, theme profiles, active viewport projection, and dialog modals.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from enum import Enum


class ThemeMode(str, Enum):
    # Authoritative 8-State Combinatorial Matrix (Day/Night x HighContrast x HighColor)
    NIGHT_STANDARD = "night_standard"
    NIGHT_HIGH_CONTRAST = "night_high_contrast"
    NIGHT_HIGH_COLOR = "night_high_color"
    NIGHT_HC_HIGH_COLOR = "night_hc_high_color"
    DAY_STANDARD = "day_standard"
    DAY_HIGH_CONTRAST = "day_high_contrast"
    DAY_HIGH_COLOR = "day_high_color"
    DAY_HC_HIGH_COLOR = "day_hc_high_color"

    # Compatibility Aliases
    DARK = "night_standard"
    LIGHT = "day_standard"
    NORD = "night_high_color"
    HIGH_CONTRAST = "night_high_contrast"


class ProjectionMode(str, Enum):
    PERSPECTIVE = "perspective"
    ORTHOGRAPHIC = "orthographic"


@dataclass
class PanelState:
    panel_id: str
    is_open: bool = True
    width_pixels: int = 320
    height_pixels: int = 240
    dock_position: str = "left"  # left, right, top, bottom


@dataclass
class WindowLayout:
    theme: ThemeMode = ThemeMode.DARK
    projection: ProjectionMode = ProjectionMode.PERSPECTIVE
    show_top_toolbar: bool = True
    show_sliding_drawer_left: bool = True
    show_sliding_drawer_right: bool = True
    show_status_bar: bool = True
    show_trackball_gizmo: bool = True
    active_modal_id: Optional[str] = None
    panels: Dict[str, PanelState] = field(default_factory=lambda: {
        "panel_assembly_tree": PanelState("panel_assembly_tree", True, 280, 0, "left"),
        "panel_properties": PanelState("panel_properties", True, 320, 0, "right"),
        "panel_feature_history": PanelState("panel_feature_history", False, 280, 200, "bottom"),
        "panel_ai_console": PanelState("panel_ai_console", False, 360, 300, "right"),
    })


class AppWindow:
    """
    High-level application window container representing the unified CAD UI state.
    Enforces sliding drawer top clamping: calc(var(--ribbon-height) + 12px).
    """

    def __init__(self, title: str = "GeoParametric3D Workstation", width: int = 1920, height: int = 1080) -> None:
        self.title: str = title
        self.width: int = width
        self.height: int = height
        self.layout: WindowLayout = WindowLayout()
        self._subscribers: List[Any] = []

    def set_theme(self, theme: ThemeMode) -> None:
        self.layout.theme = theme
        self._notify_change("theme", theme.value)

    def toggle_panel(self, panel_id: str) -> bool:
        if panel_id in self.layout.panels:
            panel = self.layout.panels[panel_id]
            panel.is_open = not panel.is_open
            self._notify_change("panel_toggle", {"panel_id": panel_id, "is_open": panel.is_open})
            return panel.is_open
        return False

    def open_modal(self, modal_id: str) -> None:
        self.layout.active_modal_id = modal_id
        self._notify_change("modal_open", {"modal_id": modal_id})

    def close_modal(self) -> None:
        modal_id = self.layout.active_modal_id
        self.layout.active_modal_id = None
        self._notify_change("modal_close", {"modal_id": modal_id})

    def set_projection(self, projection: ProjectionMode) -> None:
        self.layout.projection = projection
        self._notify_change("projection", projection.value)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes layout state for JSON transmission to client webview."""
        return {
            "title": self.title,
            "dimensions": {"width": self.width, "height": self.height},
            "theme": self.layout.theme.value,
            "projection": self.layout.projection.value,
            "show_top_toolbar": self.layout.show_top_toolbar,
            "show_trackball_gizmo": self.layout.show_trackball_gizmo,
            "active_modal_id": self.layout.active_modal_id,
            "panels": {
                pid: {
                    "is_open": p.is_open,
                    "width": p.width_pixels,
                    "height": p.height_pixels,
                    "dock": p.dock_position,
                }
                for pid, p in self.layout.panels.items()
            }
        }

    def subscribe(self, callback: Any) -> None:
        if callback not in self._subscribers:
            self._subscribers.append(callback)

    def _notify_change(self, event_type: str, data: Any) -> None:
        for sub in self._subscribers:
            try:
                sub(event_type, data)
            except Exception:
                pass
