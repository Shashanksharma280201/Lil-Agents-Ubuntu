"""
app.py — Gtk.Application entry point for lil-agents.

Creates two CharacterWindows (Ali and Adi), positions them above the GNOME
taskbar, and runs the GTK main loop.

Phase 1 delivers: transparent colored rectangles above the taskbar.
Phase 2: sprite animation via SpriteAnimator (walk state + GLib tick callback).
"""
import sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gio

from lil_agents.character_window import CharacterWindow
from lil_agents.taskbar_geometry import get_taskbar_geometry, is_compositing_active
from lil_agents.config import load as load_config
from lil_agents.sprite_animator import SpriteAnimator
from lil_agents.asset_pipeline import ensure_assets

# Character colors (green for Ali, orange for Adi)
ALI_COLOR = (0.4, 0.72, 0.55, 0.9)   # green
ADI_COLOR = (1.0, 0.40, 0.0,  0.9)   # orange


class LilAgentsApp(Gtk.Application):
    """
    Top-level application. Manages the two character windows and app lifecycle.

    Responsibilities:
    - Create CharacterWindow instances for Ali and Adi
    - Position them above the taskbar using taskbar_geometry
    - Handle graceful shutdown (close windows, stop GTK loop)
    - Print degraded-mode warning if compositing is unavailable (WIN-05)
    """

    def __init__(self):
        super().__init__(
            application_id="com.lil-agents.app",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self.ali_window = None
        self.adi_window = None
        self._config = load_config()
        self._animator = None
        self.connect("shutdown", self._on_shutdown)

    def do_activate(self):
        """
        Called when the application is activated (after do_startup).
        Creates and shows both character windows.
        """
        if not is_compositing_active():
            print(
                "WARNING: No compositor detected. Transparent windows require a compositor.\n"
                "On Ubuntu 22.04 GNOME + X11, Mutter provides compositing by default.\n"
                "Characters will appear with solid (opaque) backgrounds in degraded mode.",
                file=sys.stderr,
            )

        size = self._config.character_size

        # Ali: initial position left-of-center (position_progress=0.3)
        # Adi: initial position right-of-center (position_progress=0.7)
        # Y offsets from LilAgentsController.swift: char1.yOffset=-3, char2.yOffset=-7
        self.ali_window = CharacterWindow(
            name="Ali",
            color_rgba=ALI_COLOR,
            position_progress=0.3,
            y_offset=-3,
            size=size,
        )
        self.adi_window = CharacterWindow(
            name="Adi",
            color_rgba=ADI_COLOR,
            position_progress=0.7,
            y_offset=-7,
            size=size,
        )

        # Show and position both windows
        self.ali_window.show_and_position()
        self.adi_window.show_and_position()

        # Register windows with the application so GTK knows about them
        self.add_window(self.ali_window)
        self.add_window(self.adi_window)

        # Prevent accidental close
        self.ali_window.connect("delete-event", self._on_window_delete)
        self.adi_window.connect("delete-event",  self._on_window_delete)

        # Phase 2: Check for sprite assets (non-blocking — only prints status)
        asset_status = ensure_assets()
        if not asset_status["all_ok"]:
            print(
                "[app] Sprite frames not yet extracted — characters will use "
                "placeholder rectangles.\n"
                "[app] To extract frames: python -m lil_agents.asset_pipeline"
            )

        # Phase 2: Start sprite animation
        self._animator = SpriteAnimator(
            ali_window=self.ali_window,
            adi_window=self.adi_window,
            config=self._config,
        )
        self._animator.start()

        geo = get_taskbar_geometry()
        print(
            f"lil-agents: Ali and Adi are live above the taskbar "
            f"(y={geo.taskbar_top_y}, height={geo.taskbar_height}px). "
            f"Ctrl+C to quit."
        )

    def _on_window_delete(self, window, event):
        """Prevent accidental close via delete event."""
        return True  # True = suppress default close behavior

    def _on_shutdown(self, app):
        """Stop animator on app shutdown."""
        if self._animator is not None:
            self._animator.stop()

    def quit_app(self):
        """Clean shutdown: stop animator, hide windows, quit GTK loop."""
        if self._animator is not None:
            self._animator.stop()
        if self.ali_window:
            self.ali_window.hide()
        if self.adi_window:
            self.adi_window.hide()
        self.quit()
