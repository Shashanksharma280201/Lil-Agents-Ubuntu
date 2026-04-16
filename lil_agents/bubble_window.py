"""
bubble_window.py — Speech bubble overlay windows for lil-agents.

Port of the WalkerCharacter bubble logic in WalkerCharacter.swift.

Two bubble types:
  - Thinking bubble: shown while AI session is busy (popover not open).
    Cycles through 26 phrases every 3–5 seconds with a 0.2s fade-out /
    0.25s fade-in transition.
  - Completion bubble: shown for 3 seconds after a turn completes.
    Same visual but green border/text.

A BubbleWindow is a small (max 200px wide) transparent GTK overlay drawn
with Cairo (rounded rect + tail pointing down toward the character's head).
It is always-on-top, sticky, skip-taskbar/pager.

Requirements: BUBBLE-01 through BUBBLE-06
"""
from __future__ import annotations

import math
import random
from typing import Optional

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib
import cairo

from .popover_theme import PopoverTheme, get_theme, theme_with_character_color, RGBA

# ---------------------------------------------------------------------------
# Thinking phrase pool (BUBBLE-02: 26 phrases)
# ---------------------------------------------------------------------------

THINKING_PHRASES = [
    "thinking…",
    "hold on…",
    "let me check…",
    "one sec…",
    "on it…",
    "working…",
    "hmm…",
    "processing…",
    "looking that up…",
    "give me a moment…",
    "digging in…",
    "almost…",
    "calculating…",
    "searching…",
    "reading…",
    "writing…",
    "let me think…",
    "figuring it out…",
    "checking…",
    "analyzing…",
    "scanning…",
    "reasoning…",
    "connecting…",
    "considering…",
    "evaluating…",
    "just a sec…",
]

# Bubble geometry
BUBBLE_MAX_WIDTH  = 200
BUBBLE_MIN_WIDTH  = 80
BUBBLE_HEIGHT     = 32
BUBBLE_PADDING_X  = 12
BUBBLE_PADDING_Y  = 8
TAIL_HEIGHT       = 10
TAIL_WIDTH        = 14
CORNER_RADIUS     = 10
FONT_SIZE         = 8   # pt

# Timing constants (seconds)
PHRASE_INTERVAL_MIN  = 3.0
PHRASE_INTERVAL_MAX  = 5.0
FADE_OUT_DURATION    = 0.20   # seconds
FADE_IN_DURATION     = 0.25   # seconds
COMPLETION_DURATION  = 3.0    # seconds

# Animation tick interval
TICK_MS = 30   # ~33 fps


class BubbleWindow(Gtk.Window):
    """
    A single speech bubble window that floats above one CharacterWindow.

    Usage::
        bubble = BubbleWindow(char_window, theme_name="peach", char_color=ALI_COLOR)
        bubble.start_thinking()   # begin cycling phrases
        bubble.stop_thinking()    # hide the thinking bubble
        bubble.show_completion()  # show "done" bubble for 3s
    """

    def __init__(
        self,
        char_window: Gtk.Window,
        theme_name: str = "peach",
        char_color: Optional[RGBA] = None,
    ) -> None:
        super().__init__(type=Gtk.WindowType.TOPLEVEL)

        self._char_window  = char_window
        self._theme_name   = theme_name
        self._char_color   = char_color

        # Current display state
        self._text          = ""
        self._is_completion = False
        self._alpha         = 1.0    # 0.0–1.0 for fade animation

        # Phrase cycling state
        self._cycling       = False
        self._phrase_idx    = 0
        self._last_phrase   = ""
        self._cycle_timer   = 0      # GLib source ID
        self._tick_timer    = 0      # animation tick source ID

        # Fade state: 'none' | 'out' | 'in'
        self._fade_state    = "none"
        self._next_text     = ""
        self._fade_elapsed  = 0.0
        self._last_tick_ms  = 0

        # Completion auto-dismiss timer
        self._dismiss_timer = 0

        self._setup_window()
        self._drawing_area = Gtk.DrawingArea()
        self._drawing_area.connect("draw", self._on_draw)
        self.add(self._drawing_area)
        self.hide()

    # ------------------------------------------------------------------
    # Window setup
    # ------------------------------------------------------------------

    def _setup_window(self) -> None:
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.stick()

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.set_app_paintable(True)

        # Transparent background
        css = b"window { background-color: rgba(0,0,0,0); }"
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start_thinking(self) -> None:
        """
        Begin cycling thinking phrases above the character (BUBBLE-01).
        Only active when the popover is not open and a session is busy.
        """
        if self._cycling:
            return
        self._cycling       = True
        self._is_completion = False
        self._cancel_timers()
        self._show_phrase(self._pick_phrase())
        self._schedule_next_phrase()

    def stop_thinking(self) -> None:
        """Hide the thinking bubble and stop phrase cycling (BUBBLE-01)."""
        self._cycling = False
        self._cancel_timers()
        self.hide()

    def show_completion(self, text: str = "done!") -> None:
        """
        Show a completion bubble for COMPLETION_DURATION seconds (BUBBLE-04).
        Styled with done_border / done_text colors.
        """
        self._cancel_timers()
        self._cycling       = False
        self._is_completion = True
        self._show_phrase(text)

        # Auto-dismiss after 3 seconds
        self._dismiss_timer = GLib.timeout_add(
            int(COMPLETION_DURATION * 1000), self._on_dismiss_timer
        )

    def set_theme(self, theme_name: str) -> None:
        """Update theme; redraws if visible."""
        self._theme_name = theme_name
        if self.get_visible():
            self._drawing_area.queue_draw()

    # ------------------------------------------------------------------
    # Internal: phrase management
    # ------------------------------------------------------------------

    def _pick_phrase(self) -> str:
        """Random phrase, avoiding immediate repetition."""
        candidates = [p for p in THINKING_PHRASES if p != self._last_phrase]
        if not candidates:
            candidates = THINKING_PHRASES
        phrase = random.choice(candidates)
        self._last_phrase = phrase
        return phrase

    def _show_phrase(self, text: str) -> None:
        """Immediately display text (no fade)."""
        self._text  = text
        self._alpha = 1.0
        self._fade_state = "none"
        self._update_size_and_position()
        self.show_all()
        self._drawing_area.queue_draw()

    def _schedule_next_phrase(self) -> None:
        """Schedule the next phrase rotation after a random interval."""
        if not self._cycling:
            return
        delay_ms = int(
            random.uniform(PHRASE_INTERVAL_MIN, PHRASE_INTERVAL_MAX) * 1000
        )
        self._cycle_timer = GLib.timeout_add(delay_ms, self._on_cycle_timer)

    def _on_cycle_timer(self) -> bool:
        """Start a fade-out → fade-in transition to the next phrase."""
        if not self._cycling:
            return False
        self._next_text   = self._pick_phrase()
        self._fade_state  = "out"
        self._fade_elapsed = 0.0
        self._last_tick_ms = GLib.get_monotonic_time() // 1000
        if self._tick_timer:
            GLib.source_remove(self._tick_timer)
        self._tick_timer = GLib.timeout_add(TICK_MS, self._on_tick)
        return False  # don't repeat; new timer scheduled after transition

    def _on_tick(self) -> bool:
        """Animation tick for fade transitions."""
        now_ms = GLib.get_monotonic_time() // 1000
        dt = (now_ms - self._last_tick_ms) / 1000.0
        self._last_tick_ms = now_ms

        if self._fade_state == "out":
            self._fade_elapsed += dt
            progress = min(self._fade_elapsed / FADE_OUT_DURATION, 1.0)
            self._alpha = 1.0 - progress
            self._drawing_area.queue_draw()
            if progress >= 1.0:
                # Swap to new text, start fade-in
                self._text         = self._next_text
                self._alpha        = 0.0
                self._fade_state   = "in"
                self._fade_elapsed = 0.0
                self._update_size_and_position()
                self._drawing_area.queue_draw()

        elif self._fade_state == "in":
            self._fade_elapsed += dt
            progress = min(self._fade_elapsed / FADE_IN_DURATION, 1.0)
            self._alpha = progress
            self._drawing_area.queue_draw()
            if progress >= 1.0:
                self._alpha      = 1.0
                self._fade_state = "none"
                self._drawing_area.queue_draw()
                self._tick_timer = 0
                # Schedule next phrase rotation
                self._schedule_next_phrase()
                return False  # stop tick

        return True  # keep ticking

    def _on_dismiss_timer(self) -> bool:
        """Auto-dismiss the completion bubble after 3 seconds."""
        self._dismiss_timer = 0
        self.hide()
        return False

    def _cancel_timers(self) -> None:
        if self._cycle_timer:
            GLib.source_remove(self._cycle_timer)
            self._cycle_timer = 0
        if self._tick_timer:
            GLib.source_remove(self._tick_timer)
            self._tick_timer = 0
        if self._dismiss_timer:
            GLib.source_remove(self._dismiss_timer)
            self._dismiss_timer = 0

    # ------------------------------------------------------------------
    # Sizing & positioning
    # ------------------------------------------------------------------

    def _measure_text(self, text: str) -> int:
        """Approximate pixel width of text at FONT_SIZE pt."""
        # Rough estimate: 6px per character at FONT_SIZE=8pt
        return min(
            max(int(len(text) * 6.2 + BUBBLE_PADDING_X * 2), BUBBLE_MIN_WIDTH),
            BUBBLE_MAX_WIDTH,
        )

    def _update_size_and_position(self) -> None:
        """Resize window to fit text and reposition above character."""
        text_w = self._measure_text(self._text)
        total_h = BUBBLE_HEIGHT + TAIL_HEIGHT

        self.set_default_size(text_w, total_h)
        self.resize(text_w, total_h)
        self._drawing_area.set_size_request(text_w, total_h)

        self._reposition()

    def _reposition(self) -> None:
        """Place bubble centered above and slightly above the character."""
        char_x, char_y = self._char_window.get_position()
        char_w = self._char_window.get_allocated_width()

        bw = self._drawing_area.get_allocated_width()
        if bw <= 1:
            bw, _ = self.get_size()

        x = char_x + char_w // 2 - bw // 2
        y = char_y - BUBBLE_HEIGHT - TAIL_HEIGHT - 8

        # Clamp to screen
        screen = self.get_screen()
        sw = screen.get_width()
        x = max(4, min(x, sw - bw - 4))
        y = max(4, y)

        self.move(x, y)

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def _on_draw(self, widget, cr: cairo.Context) -> bool:
        t = self._effective_theme()
        w = widget.get_allocated_width()
        h = widget.get_allocated_height()
        alpha = self._alpha

        # Clear to transparent
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        if not self._text or alpha <= 0.01:
            return False

        bh = BUBBLE_HEIGHT
        r  = CORNER_RADIUS

        # Choose colors based on completion/thinking
        if self._is_completion:
            bg_rgba   = t.bubble_bg
            brd_rgba  = t.bubble_done_border
            txt_rgba  = t.bubble_done_text
        else:
            bg_rgba   = t.bubble_bg
            brd_rgba  = t.bubble_border
            txt_rgba  = t.bubble_text

        # Apply fade alpha
        bg  = bg_rgba[:3]  + (bg_rgba[3]  * alpha,)
        brd = brd_rgba[:3] + (brd_rgba[3] * alpha,)
        txt = txt_rgba[:3] + (txt_rgba[3] * alpha,)

        # ---- Bubble body ----
        _rounded_rect(cr, 0, 0, w, bh, r)
        cr.set_source_rgba(*bg)
        cr.fill_preserve()
        cr.set_source_rgba(*brd)
        cr.set_line_width(1.5)
        cr.stroke()

        # ---- Tail (triangle pointing down) ----
        cx = w / 2
        tx = cx - TAIL_WIDTH / 2
        cr.move_to(tx, bh)
        cr.line_to(cx, bh + TAIL_HEIGHT)
        cr.line_to(tx + TAIL_WIDTH, bh)
        cr.close_path()
        cr.set_source_rgba(*bg)
        cr.fill_preserve()
        cr.set_source_rgba(*brd)
        cr.set_line_width(1.5)
        cr.stroke()

        # ---- Text ----
        cr.set_source_rgba(*txt)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(FONT_SIZE * 1.33)   # approximate pt→px (96dpi)
        extents = cr.text_extents(self._text)
        tx2 = (w - extents.width) / 2 - extents.x_bearing
        ty  = (bh - extents.height) / 2 - extents.y_bearing
        cr.move_to(tx2, ty)
        cr.show_text(self._text)

        return False

    def _effective_theme(self) -> PopoverTheme:
        t = get_theme(self._theme_name)
        if self._char_color is not None:
            t = theme_with_character_color(t, self._char_color)
        return t


# ---------------------------------------------------------------------------
# Cairo helper
# ---------------------------------------------------------------------------

def _rounded_rect(cr: cairo.Context, x, y, w, h, r) -> None:
    cr.new_sub_path()
    cr.arc(x + w - r, y + r,     r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0,             math.pi / 2)
    cr.arc(x + r,     y + h - r, r, math.pi / 2,   math.pi)
    cr.arc(x + r,     y + r,     r, math.pi,        3 * math.pi / 2)
    cr.close_path()
