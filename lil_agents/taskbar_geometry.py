"""
taskbar_geometry.py — GNOME taskbar geometry detection via EWMH.

Port of DockVisibility.swift for Linux/GNOME/X11.
Reads _NET_WORKAREA via Gdk.Monitor.get_workarea() (EWMH standard).
"""
import gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk
from dataclasses import dataclass


@dataclass(frozen=True)
class TaskbarGeometry:
    """Taskbar position and walk zone for one monitor."""
    # Walk zone (where characters move)
    taskbar_x: int        # left edge of taskbar / walk zone
    taskbar_width: int    # full taskbar width
    taskbar_top_y: int    # pixel row at the TOP of the taskbar (characters sit here)
    taskbar_height: int   # taskbar height in pixels (0 = autohide / no bottom panel)
    # Full screen geometry for clamping popover positions
    screen_x: int
    screen_y: int
    screen_width: int
    screen_height: int


def is_compositing_active() -> bool:
    """
    Return True if an active compositor (Mutter/GNOME) provides RGBA visuals.
    Must return True for transparent windows to work.
    """
    screen = Gdk.Screen.get_default()
    if screen is None:
        return False
    visual = screen.get_rgba_visual()
    return visual is not None and screen.is_composited()


def get_taskbar_geometry() -> TaskbarGeometry:
    """
    Read primary monitor geometry and workarea to compute taskbar position.

    _NET_WORKAREA (read by Gdk.Monitor.get_workarea() on X11) is the screen
    rectangle excluding all reserved panels.

    Layout detection:
    - bottom_reserved = screen_bottom - workarea_bottom  (bottom panel height, e.g. 48px)
    - top_reserved    = workarea_top   - screen_top       (top menu bar height, e.g. 27px)

    Characters always sit at the BOTTOM of the workarea:
      taskbar_top_y = workarea.y + workarea.height

    On systems with a bottom panel (classic Ubuntu):
      taskbar_height > 0, characters sit on top of the panel
    On systems with only a top bar (this machine, GNOME top panel only):
      taskbar_height = 0, characters sit at the screen bottom edge
    """
    display = Gdk.Display.get_default()
    if display is None:
        raise RuntimeError("No GDK display available")

    monitor = display.get_primary_monitor()
    if monitor is None:
        monitor = display.get_monitor(0)
    if monitor is None:
        raise RuntimeError("No monitors found")

    geo  = monitor.get_geometry()   # full screen rect
    work = monitor.get_workarea()   # screen minus all panels

    # Pixels reserved at the bottom of the screen by a bottom panel
    bottom_reserved = (geo.y + geo.height) - (work.y + work.height)

    # Characters always sit at the bottom of the usable workarea
    taskbar_top_y = work.y + work.height

    return TaskbarGeometry(
        taskbar_x=geo.x,
        taskbar_width=geo.width,
        taskbar_top_y=taskbar_top_y,
        taskbar_height=max(bottom_reserved, 0),
        screen_x=geo.x,
        screen_y=geo.y,
        screen_width=geo.width,
        screen_height=geo.height,
    )


def should_show_characters(geo: TaskbarGeometry) -> bool:
    """
    Determine whether characters should be shown for this geometry.

    Port of DockVisibility.shouldShowCharacters():
    Always show on the primary monitor regardless of panel configuration.
    """
    return True
