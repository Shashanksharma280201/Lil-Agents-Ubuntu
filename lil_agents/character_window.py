"""
character_window.py — Transparent frameless always-on-top GTK3 window.

Port of CharacterContentView.swift (macOS NSWindow + AVPlayerLayer).
Phase 1 placeholder: draws a solid colored rectangle instead of sprite video.
Sprite animation is added in Phase 2 without changing the window infrastructure.

Critical initialization order (must not be reordered):
  1. Set RGBA visual + app_paintable  (before show_all)
  2. Set window manager hints         (before show_all)
  3. Connect draw handler             (before show_all)
  4. show_all()
  5. Move to position                 (after show — X11 ignores pre-map moves)
"""
import math
import sys
import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib

from lil_agents.taskbar_geometry import (
    TaskbarGeometry,
    get_taskbar_geometry,
    is_compositing_active,
)

# Character size heights in pixels (from WalkerCharacter.swift CharacterSize enum)
CHARACTER_SIZES = {"large": 200, "medium": 150, "small": 100}
# Video aspect ratio from WalkerCharacter.swift: videoWidth=1080, videoHeight=1920
VIDEO_ASPECT = 1080 / 1920  # 0.5625 — width / height

# Alpha threshold below which a click is considered to pass through (0-255)
HIT_TEST_ALPHA_THRESHOLD = 30


def _round_rect(cr, x: float, y: float, w: float, h: float, r: float):
    """Draw a rounded rectangle path into Cairo context cr."""
    cr.new_sub_path()
    cr.arc(x + w - r, y + r,     r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0,             math.pi / 2)
    cr.arc(x + r,     y + h - r, r, math.pi / 2,   math.pi)
    cr.arc(x + r,     y + r,     r, math.pi,        3 * math.pi / 2)
    cr.close_path()


class CharacterWindow(Gtk.Window):
    """
    A transparent, frameless, always-on-top, sticky GTK window for one character.

    In Phase 1 this draws a colored rectangle as a placeholder.
    Phase 2 replaces _draw_character() with sprite-sheet rendering.

    Attributes:
        name (str): Character name ("Bruce" or "Jazz")
        color_rgba (tuple): (r, g, b, a) float color for the placeholder rectangle
        position_progress (float): 0.0=left, 1.0=right of walk zone
        y_offset (int): Per-character vertical pixel offset (Bruce=-3, Jazz=-7)
        compositing (bool): True if RGBA visual is available
    """

    def __init__(
        self,
        name: str,
        color_rgba: tuple,
        position_progress: float = 0.5,
        y_offset: int = 0,
        size: str = "large",
    ):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.name = name
        self.color_rgba = color_rgba      # (r, g, b, a) floats
        self.position_progress = position_progress
        self.y_offset = y_offset
        self._size = size
        self.compositing = is_compositing_active()

        # Compute display dimensions
        height = CHARACTER_SIZES.get(size, 200)
        self._display_height = height
        self._display_width = int(height * VIDEO_ASPECT)

        # Sprite frame rendering (set by SpriteAnimator in Phase 2)
        self._current_pixbuf = None    # GdkPixbuf.Pixbuf | None
        self._flip_x = False           # True = mirror horizontally (walking left)

        # In-memory Cairo surface for per-pixel hit testing
        # Drawn to in _on_draw, sampled in _on_button_press
        self._hit_surface = None

        # Callback invoked when an opaque pixel is clicked
        # Signature: on_click(character_window)
        self.on_click = None

        self._setup_visual()
        self._setup_hints()
        self._setup_drawing_area()
        self._setup_css()

    # ------------------------------------------------------------------
    # Initialization helpers (called from __init__ in this exact order)
    # ------------------------------------------------------------------

    def _setup_visual(self):
        """Enable per-pixel alpha. Must be called before show_all()."""
        screen = self.get_screen()
        if self.compositing:
            visual = screen.get_rgba_visual()
            if visual:
                self.set_visual(visual)
                self.set_app_paintable(True)
        else:
            print(
                f"[{self.name}] WARNING: Compositor not active. "
                "Running in degraded (opaque) mode.",
                file=sys.stderr,
            )

    def _setup_hints(self):
        """
        Set window manager hints for desktop overlay behavior.
        All of these MUST be called before show_all().

        DOCK hint: tells Mutter this window is a panel-level overlay.
        May cause GNOME to reserve screen struts — test with wmctrl -lG.
        If strut reservation causes problems, switch to NOTIFICATION hint.
        """
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_decorated(False)         # no title bar — MUST be before show()
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)  # no taskbar entry
        self.set_skip_pager_hint(True)    # no alt-tab switcher entry
        self.stick()                      # visible on all workspaces

        # Pitfall 7: re-assert keep_above after GNOME potentially reassigns stacking
        # (happens after workspace switch, screen lock, fullscreen app exit)
        self.connect("map-event", self._on_map_event)

    def _setup_drawing_area(self):
        """Create DrawingArea; connect draw and click handlers."""
        self._drawing_area = Gtk.DrawingArea()
        self._drawing_area.set_size_request(self._display_width, self._display_height)

        # Draw signal: clears to transparent then draws character
        self._drawing_area.connect("draw", self._on_draw)

        # Click handler for hit-testing
        self._drawing_area.set_events(
            self._drawing_area.get_events()
            | Gdk.EventMask.BUTTON_PRESS_MASK
        )
        self._drawing_area.connect("button-press-event", self._on_button_press)

        self.add(self._drawing_area)

    def _setup_css(self):
        """
        Pitfall 1: GTK theme injects opaque CSS background even with RGBA visual.
        Force transparent background on the window widget itself.
        """
        screen = self.get_screen()
        css = b"window { background-color: rgba(0,0,0,0); }"
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _on_map_event(self, widget, event):
        """Pitfall 7: Re-assert keep_above after window is mapped/remapped."""
        self.set_keep_above(True)
        return False

    def set_frame(self, pixbuf, flip_x: bool = False) -> None:
        """
        Update the displayed sprite frame. Called by SpriteAnimator on each tick.

        Args:
            pixbuf: GdkPixbuf.Pixbuf or None (None shows placeholder rectangle)
            flip_x: True mirrors frame horizontally (character walks left)
        """
        self._current_pixbuf = pixbuf
        self._flip_x = flip_x
        self._drawing_area.queue_draw()

    def _on_draw(self, widget, cr):
        """
        Draw handler. Called by GTK every time the window needs repainting.

        Step 1: Clear to fully transparent using OPERATOR_SOURCE.
                OPERATOR_OVER (the default) composites on existing pixels.
                If we used OVER, leftover alpha from the previous frame bleeds
                into the new frame. OPERATOR_SOURCE replaces destination pixels
                unconditionally, guaranteeing a clean transparent base.

        Step 2: Draw the character (sprite pixbuf if available, else placeholder rect).

        Step 3: Mirror to the hit surface so _on_button_press can sample pixels.
        """
        w = widget.get_allocated_width()
        h = widget.get_allocated_height()

        # Step 1: Clear to transparent
        cr.set_source_rgba(0, 0, 0, 0)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        # Step 2: Draw character (pixbuf or placeholder)
        self._draw_character(cr, w, h)

        # Step 3: Mirror to hit surface for alpha sampling
        if (
            self._hit_surface is None
            or self._hit_surface.get_width() != w
            or self._hit_surface.get_height() != h
        ):
            self._hit_surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)

        hit_cr = cairo.Context(self._hit_surface)
        hit_cr.set_operator(cairo.OPERATOR_SOURCE)
        hit_cr.set_source_rgba(0, 0, 0, 0)
        hit_cr.paint()
        hit_cr.set_operator(cairo.OPERATOR_OVER)
        self._draw_character(hit_cr, w, h)
        self._hit_surface.flush()

        return False

    def _draw_character(self, cr, w: int, h: int):
        """
        Draw the character into the given Cairo context.

        Phase 2+: renders self._current_pixbuf scaled to (w, h), with optional
        horizontal flip for direction-of-travel.

        Fallback: colored rounded rectangle placeholder (used when frames are not
        yet extracted or on systems without sprite assets).
        """
        if self._current_pixbuf is not None:
            cr.save()
            if self._flip_x:
                # Mirror horizontally: translate to right edge, scale X by -1
                cr.translate(w, 0)
                cr.scale(-1.0, 1.0)
            pb_w = self._current_pixbuf.get_width()
            pb_h = self._current_pixbuf.get_height()
            scale_x = w / pb_w
            scale_y = h / pb_h
            cr.scale(scale_x, scale_y)
            Gdk.cairo_set_source_pixbuf(cr, self._current_pixbuf, 0, 0)
            cr.paint()
            cr.restore()
        else:
            # Placeholder: colored rounded rectangle
            r, g, b, a = self.color_rgba
            rect_w = w * 0.60
            rect_h = h * 0.70
            x = (w - rect_w) / 2
            y = (h - rect_h) / 2
            radius = 12.0
            _round_rect(cr, x, y, rect_w, rect_h, radius)
            cr.set_source_rgba(r, g, b, a)
            cr.fill()

    def _on_button_press(self, widget, event):
        """
        Per-pixel alpha hit-test.

        If the pixel at the click coordinates is transparent (alpha < threshold),
        the click is ignored — it passes through to whatever is beneath the window.
        If the pixel is opaque, the click is registered and on_click is called.

        Threshold of 30/255 avoids false negatives on anti-aliased sprite edges.
        """
        if self._hit_surface is None:
            return False

        x, y = int(event.x), int(event.y)
        sw = self._hit_surface.get_width()
        sh = self._hit_surface.get_height()

        if not (0 <= x < sw and 0 <= y < sh):
            return False

        # cairo.FORMAT_ARGB32 on little-endian: bytes are [B, G, R, A] per pixel
        stride = self._hit_surface.get_stride()
        data = self._hit_surface.get_data()
        offset = y * stride + x * 4
        alpha = data[offset + 3]   # alpha is byte 3 in ARGB32

        if alpha < HIT_TEST_ALPHA_THRESHOLD:
            # Transparent pixel — pass through, do not consume event
            return False

        # Opaque pixel — handle click
        print(f"[{self.name}] clicked at ({x}, {y}) alpha={alpha}")
        if self.on_click:
            self.on_click(self)
        return True

    # ------------------------------------------------------------------
    # Positioning
    # ------------------------------------------------------------------

    def position_above_taskbar(self, geo: TaskbarGeometry):
        """
        Move the window to its correct position above the taskbar.

        Y position formula (from WalkerCharacter.swift update() method):
            bottom_padding = display_height * 0.15
            y = taskbar_top_y - display_height + bottom_padding + y_offset

        X position formula:
            travel_distance = taskbar_width - display_width
            x = taskbar_x + travel_distance * position_progress
        """
        travel_distance = max(geo.taskbar_width - self._display_width, 0)
        x = geo.taskbar_x + int(travel_distance * self.position_progress)
        bottom_padding = int(self._display_height * 0.15)
        y = geo.taskbar_top_y - self._display_height + bottom_padding + self.y_offset

        self.move(x, y)

    def show_and_position(self):
        """
        Show the window then position it.

        Pitfall 8 note: move() is called AFTER show_all() because X11 ignores
        move() calls made before the window is mapped.
        """
        geo = get_taskbar_geometry()
        self.resize(self._display_width, self._display_height)
        self.show_all()
        self.position_above_taskbar(geo)

    def update_size(self, size: str):
        """Update character size (called from tray menu in Phase 6)."""
        self._size = size
        height = CHARACTER_SIZES.get(size, 200)
        self._display_height = height
        self._display_width = int(height * VIDEO_ASPECT)
        self._drawing_area.set_size_request(self._display_width, self._display_height)
        self.resize(self._display_width, self._display_height)
        geo = get_taskbar_geometry()
        self.position_above_taskbar(geo)
        self._drawing_area.queue_draw()
