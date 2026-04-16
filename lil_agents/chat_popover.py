"""
chat_popover.py — Themed chat popover window for lil-agents.

Port of TerminalView.swift + WalkerCharacter popover sheet.

420×310px GTK window that appears above a character when clicked.
Features:
  - Themed title bar (28px) with provider name, ↺ refresh and ⎘ copy buttons
  - Scrolled Gtk.TextView for streaming AI output with markdown rendering
  - Gtk.Entry input field at the bottom; Enter sends
  - Slash commands: /clear, /copy, /help
  - History replay when reopened (POP-06)
  - Session boundary marker (TERM-06)
  - Provider switching via title bar dropdown (POP-03)

Requirements: POP-01–08, TERM-01–06, THEME-01–04
"""
from __future__ import annotations

import math
import subprocess
from typing import Optional, List, Callable

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo
import cairo

from .popover_theme import PopoverTheme, get_theme, theme_with_character_color, RGBA
from .agent_session import AgentMessage, AgentSession, MessageRole, AgentProvider

# Popover dimensions (POP-01)
POPOVER_WIDTH  = 420
POPOVER_HEIGHT = 310
TITLE_HEIGHT   = 28    # title bar height
SEP_HEIGHT     = 1     # separator line
INPUT_HEIGHT   = 30
INPUT_PADDING  = 8

# Font sizes
FONT_SIZE      = 9     # points (equivalent to macOS ~11pt on HiDPI)
FONT_SIZE_CODE = 8


class ChatPopover(Gtk.Window):
    """
    Themed 420×310 chat popover that appears above a CharacterWindow.

    Usage::
        popover = ChatPopover(theme_name="peach", providers=available_providers)
        popover.set_session(session, provider_name="Claude", char_color=ALI_COLOR)
        popover.open_for_character(char_window)   # positions + shows
        popover.close()                            # hides

    Session callbacks (on_text, on_turn_complete, on_tool_use, on_tool_result,
    on_error) are wired automatically by set_session().
    """

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(
        self,
        theme_name: str = "peach",
        providers: Optional[dict] = None,    # {'claude': True, 'gemini': False}
        on_provider_changed: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(type=Gtk.WindowType.TOPLEVEL)

        self._theme_name  = theme_name
        self._providers   = providers or {}
        self._on_provider_changed = on_provider_changed
        self._char_color: Optional[RGBA] = None
        self._provider_name: str = "claude"
        self._session: Optional[AgentSession] = None

        # Streaming state
        self._is_streaming   = False
        self._current_text   = ""
        self._last_assistant = ""
        self._showing_session_marker = False

        # GTK widgets (set in _build_ui)
        self._title_label:   Optional[Gtk.Label]        = None
        self._textview:      Optional[Gtk.TextView]     = None
        self._entry:         Optional[Gtk.Entry]        = None
        self._scroll:        Optional[Gtk.ScrolledWindow] = None
        self._title_bar:     Optional[Gtk.EventBox]    = None
        self._drawing_area:  Optional[Gtk.DrawingArea] = None  # for border/bg

        # Set up window properties
        self._setup_window()
        self._build_ui()
        self.hide()

    # ------------------------------------------------------------------
    # Window setup
    # ------------------------------------------------------------------

    def _setup_window(self) -> None:
        """Configure GTK window for floating overlay behavior."""
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.stick()
        self.set_default_size(POPOVER_WIDTH, POPOVER_HEIGHT)

        # RGBA visual for transparency
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.set_app_paintable(True)

        # Draw the rounded background + border
        self.connect("draw", self._on_window_draw)
        # Keyboard events
        self.connect("key-press-event", self._on_key_press)
        # Click outside to close
        self.connect("focus-out-event", self._on_focus_out)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        """Build the layout: title bar / separator / scroll area / input."""
        t = self._effective_theme()

        outer_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(outer_vbox)

        # ---- Title bar ----
        self._title_bar = Gtk.EventBox()
        self._title_bar.set_size_request(POPOVER_WIDTH, TITLE_HEIGHT)
        self._title_bar.connect("draw", self._on_title_draw)
        outer_vbox.pack_start(self._title_bar, False, False, 0)

        title_hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        title_hbox.set_margin_start(12)
        title_hbox.set_margin_end(6)
        self._title_bar.add(title_hbox)

        self._title_label = Gtk.Label(label="")
        self._title_label.set_markup(self._provider_markup())
        self._title_label.set_halign(Gtk.Align.START)
        self._title_label.set_hexpand(True)
        title_hbox.pack_start(self._title_label, True, True, 0)

        # Refresh button
        refresh_btn = Gtk.Button(label="↺")
        refresh_btn.set_relief(Gtk.ReliefStyle.NONE)
        refresh_btn.set_focus_on_click(False)
        refresh_btn.set_tooltip_text("New session")
        refresh_btn.connect("clicked", self._on_refresh_clicked)
        self._style_title_button(refresh_btn)
        title_hbox.pack_end(refresh_btn, False, False, 2)

        # Copy button
        copy_btn = Gtk.Button(label="⎘")
        copy_btn.set_relief(Gtk.ReliefStyle.NONE)
        copy_btn.set_focus_on_click(False)
        copy_btn.set_tooltip_text("Copy last response")
        copy_btn.connect("clicked", self._on_copy_clicked)
        self._style_title_button(copy_btn)
        title_hbox.pack_end(copy_btn, False, False, 2)

        # Provider label (clickable to cycle providers) — POP-03
        if len(self._providers) > 1:
            prov_btn = Gtk.Button(label="⇄")
            prov_btn.set_relief(Gtk.ReliefStyle.NONE)
            prov_btn.set_focus_on_click(False)
            prov_btn.set_tooltip_text("Switch provider")
            prov_btn.connect("clicked", self._on_provider_cycle)
            self._style_title_button(prov_btn)
            title_hbox.pack_end(prov_btn, False, False, 2)

        # ---- Separator ----
        sep = Gtk.DrawingArea()
        sep.set_size_request(POPOVER_WIDTH, SEP_HEIGHT)
        sep.connect("draw", self._on_sep_draw)
        outer_vbox.pack_start(sep, False, False, 0)

        # ---- Scrolled text view ----
        self._scroll = Gtk.ScrolledWindow()
        self._scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._scroll.set_hexpand(True)
        self._scroll.set_vexpand(True)
        # Reserve space: POPOVER_HEIGHT - title - sep - input - margins
        scroll_h = POPOVER_HEIGHT - TITLE_HEIGHT - SEP_HEIGHT - INPUT_HEIGHT - INPUT_PADDING * 2 - 6
        self._scroll.set_min_content_height(scroll_h)
        outer_vbox.pack_start(self._scroll, True, True, 0)

        self._textview = Gtk.TextView()
        self._textview.set_editable(False)
        self._textview.set_cursor_visible(False)
        self._textview.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._textview.set_left_margin(10)
        self._textview.set_right_margin(10)
        self._textview.set_top_margin(6)
        self._textview.set_bottom_margin(4)
        self._scroll.add(self._textview)
        self._apply_textview_css()

        # ---- Input field ----
        input_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        input_box.set_margin_start(INPUT_PADDING)
        input_box.set_margin_end(INPUT_PADDING)
        input_box.set_margin_bottom(INPUT_PADDING)
        outer_vbox.pack_start(input_box, False, False, 0)

        self._entry = Gtk.Entry()
        self._entry.set_placeholder_text("message…")
        self._entry.set_hexpand(True)
        self._entry.connect("activate", self._on_entry_activate)
        self._apply_entry_css()
        input_box.pack_start(self._entry, True, True, 0)

        self.show_all()
        self.hide()

    # ------------------------------------------------------------------
    # CSS / styling helpers
    # ------------------------------------------------------------------

    def _effective_theme(self) -> PopoverTheme:
        t = get_theme(self._theme_name)
        if self._char_color is not None:
            t = theme_with_character_color(t, self._char_color)
        return t

    def _css_rgba(self, rgba: RGBA) -> str:
        r, g, b, a = rgba
        return f"rgba({int(r*255)},{int(g*255)},{int(b*255)},{a:.2f})"

    def _apply_textview_css(self) -> None:
        t = self._effective_theme()
        bg = self._css_rgba(t.popover_bg[:3] + (0.0,))   # transparent so window bg shows
        fg = self._css_rgba(t.text_primary)
        css = f"""
textview {{
    background-color: transparent;
    color: {fg};
    font-size: {FONT_SIZE}pt;
}}
textview text {{
    background-color: transparent;
    color: {fg};
}}
scrolledwindow {{
    background-color: transparent;
}}
scrollbar {{
    min-width: 4px;
    min-height: 4px;
}}
""".encode()
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        ctx = self._textview.get_style_context()
        ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        ctx2 = self._scroll.get_style_context()
        ctx2.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def _apply_entry_css(self) -> None:
        t = self._effective_theme()
        bg = self._css_rgba(t.input_bg)
        fg = self._css_rgba(t.text_primary)
        dim = self._css_rgba(t.text_dim)
        border = self._css_rgba(t.popover_border[:3] + (0.4,))
        css = f"""
entry {{
    background-color: {bg};
    color: {fg};
    font-size: {FONT_SIZE}pt;
    border-radius: 6px;
    border: 1px solid {border};
    padding: 2px 6px;
    box-shadow: none;
    min-height: {INPUT_HEIGHT - 8}px;
}}
entry:focus {{
    border-color: {self._css_rgba(t.accent[:3] + (0.8,))};
    box-shadow: none;
}}
""".encode()
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        ctx = self._entry.get_style_context()
        ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def _style_title_button(self, btn: Gtk.Button) -> None:
        t = self._effective_theme()
        fg = self._css_rgba(t.title_text)
        css = f"""
button {{
    background-color: transparent;
    border: none;
    color: {fg};
    font-size: {FONT_SIZE}pt;
    padding: 0 4px;
    min-height: 0;
    min-width: 0;
    box-shadow: none;
}}
button:hover {{
    background-color: rgba(127,127,127,0.15);
    border-radius: 4px;
}}
""".encode()
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        ctx = btn.get_style_context()
        ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def _provider_markup(self) -> str:
        t = self._effective_theme()
        fg = self._css_rgba(t.title_text)
        label = t.format_provider(self._provider_name)
        return f'<span foreground="{fg}" font="{FONT_SIZE}"><b>{label}</b></span>'

    # ------------------------------------------------------------------
    # Custom drawing
    # ------------------------------------------------------------------

    def _on_window_draw(self, widget, cr: cairo.Context) -> bool:
        """Draw rounded rect background + border for the whole window."""
        t = self._effective_theme()
        w, h = POPOVER_WIDTH, POPOVER_HEIGHT
        r = t.corner_radius

        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        # Background fill
        _rounded_rect(cr, 0, 0, w, h, r)
        bg = t.popover_bg
        cr.set_source_rgba(*bg)
        cr.fill_preserve()

        # Border stroke
        brd = t.popover_border
        cr.set_source_rgba(*brd)
        cr.set_line_width(t.border_width)
        cr.stroke()

        return False

    def _on_title_draw(self, widget, cr: cairo.Context) -> bool:
        """Draw the title bar background."""
        t = self._effective_theme()
        w, h = POPOVER_WIDTH, TITLE_HEIGHT
        r = t.corner_radius

        # Clip to rounded top corners only
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        # Draw top-rounded rect that extends down past the bottom edge
        _rounded_rect_top(cr, 0, 0, w, h, r)
        bg = t.title_bg
        cr.set_source_rgba(*bg)
        cr.fill()

        return False

    def _on_sep_draw(self, widget, cr: cairo.Context) -> bool:
        """Draw the separator line."""
        t = self._effective_theme()
        sep = t.separator
        cr.set_source_rgba(*sep)
        cr.rectangle(0, 0, POPOVER_WIDTH, SEP_HEIGHT)
        cr.fill()
        return False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_session(
        self,
        session: AgentSession,
        provider_name: str = "claude",
        char_color: Optional[RGBA] = None,
    ) -> None:
        """
        Wire a new AgentSession to this popover.
        Replaces any previously attached session callbacks.
        """
        self._session      = session
        self._provider_name = provider_name
        self._char_color   = char_color

        # Wire callbacks
        session.on_text          = self._on_session_text
        session.on_turn_complete = self._on_session_done
        session.on_tool_use      = self._on_session_tool_use
        session.on_tool_result   = self._on_session_tool_result
        session.on_error         = self._on_session_error

        # Update visual theme tint
        self._refresh_theme_visuals()

    def set_theme(self, theme_name: str) -> None:
        """Change the active theme (called from tray)."""
        self._theme_name = theme_name
        self._refresh_theme_visuals()

    def open_for_character(self, char_window: Gtk.Window) -> None:
        """
        Position the popover above char_window and show it (POP-01).
        If session has history, replay it (POP-06).
        """
        self._position_near(char_window)
        if self.get_visible():
            # Already open — just raise
            self.present()
            return

        # Replay history if session exists (POP-06)
        if self._session and self._session.history:
            self._replay_history(self._session.history)
        elif not self._showing_session_marker:
            self._append_session_marker()

        self.show_all()
        self.present()
        if self._entry:
            self._entry.grab_focus()

    def close(self) -> None:
        """Hide the popover (POP-05)."""
        self.hide()

    def is_open(self) -> bool:
        return self.get_visible()

    # ------------------------------------------------------------------
    # Positioning
    # ------------------------------------------------------------------

    def _position_near(self, char_window: Gtk.Window) -> None:
        """
        Position the popover directly above the character.
        Clamps to screen bounds so it never goes off-screen.
        """
        char_x, char_y = char_window.get_position()
        char_w = char_window.get_allocated_width()

        # Center popover horizontally above character
        x = char_x + char_w // 2 - POPOVER_WIDTH // 2
        y = char_y - POPOVER_HEIGHT - 8   # 8px gap

        # Clamp to screen
        screen = self.get_screen()
        sw = screen.get_width()
        sh = screen.get_height()
        x = max(8, min(x, sw - POPOVER_WIDTH - 8))
        y = max(8, min(y, sh - POPOVER_HEIGHT - 8))

        self.move(x, y)

    # ------------------------------------------------------------------
    # Session callbacks (all called on GTK main thread via GLib.idle_add)
    # ------------------------------------------------------------------

    def _on_session_text(self, text: str) -> None:
        """Append streaming text chunk."""
        if not self.get_visible():
            return
        # Strip leading newlines if first chunk
        if self._is_streaming is False:
            self._is_streaming = True
        cleaned = text
        if not self._current_text:
            import re
            cleaned = re.sub(r'^\n+', '', text)
        if cleaned:
            self._current_text += cleaned
            buf = self._textview.get_buffer()
            end_iter = buf.get_end_iter()
            self._insert_markdown(buf, end_iter, cleaned)
            self._scroll_to_bottom()

    def _on_session_done(self) -> None:
        """Turn complete — record last assistant text, fire any external hook."""
        if self._current_text:
            self._last_assistant = self._current_text
        self._current_text = ""
        self._is_streaming = False
        # Ensure a trailing newline in the buffer
        if self.get_visible():
            buf = self._textview.get_buffer()
            end_iter = buf.get_end_iter()
            if buf.get_char_count() > 0 and not buf.get_text(
                buf.get_start_iter(), end_iter, True
            ).endswith("\n"):
                buf.insert(end_iter, "\n")
            self._scroll_to_bottom()

    def _on_session_tool_use(self, tool_name: str, tool_input: dict) -> None:
        if not self.get_visible():
            return
        summary = _tool_display_summary(tool_name, tool_input)
        buf = self._textview.get_buffer()
        end_iter = buf.get_end_iter()
        self._append_tool_use(buf, end_iter, tool_name, summary)
        self._scroll_to_bottom()

    def _on_session_tool_result(self, summary: str, is_error: bool) -> None:
        if not self.get_visible():
            return
        buf = self._textview.get_buffer()
        end_iter = buf.get_end_iter()
        self._append_tool_result(buf, end_iter, summary, is_error)
        self._scroll_to_bottom()

    def _on_session_error(self, msg: str) -> None:
        if not self.get_visible():
            return
        buf = self._textview.get_buffer()
        end_iter = buf.get_end_iter()
        t = self._effective_theme()
        self._insert_colored(buf, end_iter, msg + "\n", t.error)
        self._scroll_to_bottom()

    # ------------------------------------------------------------------
    # Input handling
    # ------------------------------------------------------------------

    def _on_entry_activate(self, entry: Gtk.Entry) -> None:
        """Enter key in input field — handle slash commands or send to session."""
        text = entry.get_text().strip()
        if not text:
            return
        entry.set_text("")

        if self._handle_slash_command(text):
            return

        # Clear session marker if showing
        if self._showing_session_marker:
            buf = self._textview.get_buffer()
            buf.set_text("")
            self._showing_session_marker = False

        # Append user message to display
        self._append_user_message(text)
        self._is_streaming = False
        self._current_text = ""

        # Send to session
        if self._session:
            self._session.send(text)

    def _handle_slash_command(self, text: str) -> bool:
        """Return True if text was a slash command (and was handled)."""
        if not text.startswith("/"):
            return False

        cmd = text.lower().strip()
        t = self._effective_theme()
        buf = self._textview.get_buffer()
        end_iter = buf.get_end_iter()

        if cmd == "/clear":
            buf.set_text("")
            self._current_text = ""
            self._is_streaming = False
            self._showing_session_marker = False
            # Restart session
            if self._session:
                self._session.terminate()
                self._session.start()
                self._append_session_marker()
            return True

        if cmd == "/copy":
            to_copy = self._last_assistant or "nothing to copy yet"
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(to_copy, -1)
            clipboard.store()
            self._insert_colored(buf, buf.get_end_iter(), "  ✓ copied to clipboard\n", t.success)
            self._scroll_to_bottom()
            return True

        if cmd == "/help":
            self._append_help(buf, buf.get_end_iter())
            self._scroll_to_bottom()
            return True

        # Unknown command
        self._insert_colored(
            buf, buf.get_end_iter(),
            f"  unknown command: {text} (try /help)\n",
            t.error,
        )
        self._scroll_to_bottom()
        return True

    def _on_key_press(self, widget, event: Gdk.EventKey) -> bool:
        """Escape closes the popover (POP-05)."""
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _on_focus_out(self, widget, event) -> bool:
        """Close when focus leaves (click outside — POP-05)."""
        # Delay slightly so clicks on child widgets don't trigger this
        GLib.timeout_add(150, self._check_focus_and_close)
        return False

    def _check_focus_and_close(self) -> bool:
        """Close only if no child widget has focus."""
        if self.get_visible() and not self.is_active():
            self.close()
        return False  # don't repeat

    def _on_refresh_clicked(self, btn) -> None:
        """Refresh = new session (POP-04)."""
        buf = self._textview.get_buffer()
        buf.set_text("")
        self._current_text = ""
        self._is_streaming = False
        self._showing_session_marker = False
        if self._session:
            self._session.terminate()
            self._session.start()
        self._append_session_marker()

    def _on_copy_clicked(self, btn) -> None:
        """Copy last assistant response (POP-04)."""
        to_copy = self._last_assistant or "nothing to copy yet"
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(to_copy, -1)
        clipboard.store()
        t = self._effective_theme()
        buf = self._textview.get_buffer()
        self._insert_colored(buf, buf.get_end_iter(), "  ✓ copied\n", t.success)
        self._scroll_to_bottom()

    def _on_provider_cycle(self, btn) -> None:
        """Cycle through available providers (POP-03)."""
        available = [k for k, v in self._providers.items() if v]
        if len(available) < 2:
            return
        try:
            idx = available.index(self._provider_name)
            next_prov = available[(idx + 1) % len(available)]
        except ValueError:
            next_prov = available[0]

        self._provider_name = next_prov
        if self._title_label:
            self._title_label.set_markup(self._provider_markup())

        if self._on_provider_changed:
            self._on_provider_changed(next_prov)

    # ------------------------------------------------------------------
    # Text-buffer helpers
    # ------------------------------------------------------------------

    def _get_or_create_tag(self, buf: Gtk.TextBuffer, tag_name: str, **props) -> Gtk.TextTag:
        """Get existing tag by name or create with given properties."""
        tag_table = buf.get_tag_table()
        tag = tag_table.lookup(tag_name)
        if tag is None:
            tag = buf.create_tag(tag_name, **props)
        return tag

    def _make_tags(self, buf: Gtk.TextBuffer) -> None:
        """Ensure all standard tags exist in the buffer."""
        t = self._effective_theme()
        r, g, b, a = t.text_primary

        def c(rgba):
            r2, g2, b2, a2 = rgba
            return Gdk.RGBA(red=r2, green=g2, blue=b2, alpha=a2)

        self._get_or_create_tag(buf, "primary",
            foreground_rgba=c(t.text_primary),
            font=f"Sans {FONT_SIZE}")
        self._get_or_create_tag(buf, "dim",
            foreground_rgba=c(t.text_dim),
            font=f"Sans {FONT_SIZE}")
        self._get_or_create_tag(buf, "accent",
            foreground_rgba=c(t.accent),
            font=f"Sans {FONT_SIZE}")
        self._get_or_create_tag(buf, "accent_bold",
            foreground_rgba=c(t.accent),
            font=f"Sans Bold {FONT_SIZE}")
        self._get_or_create_tag(buf, "bold",
            foreground_rgba=c(t.text_primary),
            font=f"Sans Bold {FONT_SIZE}")
        self._get_or_create_tag(buf, "error",
            foreground_rgba=c(t.error),
            font=f"Sans {FONT_SIZE}")
        self._get_or_create_tag(buf, "success",
            foreground_rgba=c(t.success),
            font=f"Sans {FONT_SIZE}")
        self._get_or_create_tag(buf, "code",
            foreground_rgba=c(t.accent),
            font=f"Monospace {FONT_SIZE_CODE}",
            background_rgba=c(t.input_bg))
        self._get_or_create_tag(buf, "code_block",
            foreground_rgba=c(t.text_primary),
            font=f"Monospace {FONT_SIZE_CODE}",
            background_rgba=c(t.input_bg))
        self._get_or_create_tag(buf, "user_prefix",
            foreground_rgba=c(t.accent),
            font=f"Sans Bold {FONT_SIZE}")
        self._get_or_create_tag(buf, "user_text",
            foreground_rgba=c(t.text_primary),
            font=f"Sans Bold {FONT_SIZE}")
        self._get_or_create_tag(buf, "tool_name",
            foreground_rgba=c(t.accent),
            font=f"Sans Bold {FONT_SIZE}")
        self._get_or_create_tag(buf, "tool_result_ok",
            foreground_rgba=c(t.success),
            font=f"Sans Bold {FONT_SIZE}")
        self._get_or_create_tag(buf, "tool_result_err",
            foreground_rgba=c(t.error),
            font=f"Sans Bold {FONT_SIZE}")

    def _insert_colored(
        self,
        buf: Gtk.TextBuffer,
        it: Gtk.TextIter,
        text: str,
        rgba: RGBA,
    ) -> None:
        """Insert text with a one-off color tag."""
        self._make_tags(buf)
        r, g, b, a = rgba
        color = Gdk.RGBA(red=r, green=g, blue=b, alpha=a)
        tag = buf.create_tag(None, foreground_rgba=color, font=f"Sans {FONT_SIZE}")
        buf.insert_with_tags(it, text, tag)

    def _append_user_message(self, text: str) -> None:
        """Append '> user text' in accent/bold style (TERM-02)."""
        buf = self._textview.get_buffer()
        self._make_tags(buf)
        end = buf.get_end_iter()
        # Ensure separation
        if buf.get_char_count() > 0:
            t = buf.get_text(buf.get_start_iter(), end, True)
            if not t.endswith("\n"):
                buf.insert(end, "\n")
            end = buf.get_end_iter()
            buf.insert(end, "\n")
            end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "> ", "user_prefix")
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, text + "\n", "user_text")
        self._scroll_to_bottom()

    def _append_tool_use(
        self, buf: Gtk.TextBuffer, it: Gtk.TextIter, tool_name: str, summary: str
    ) -> None:
        """Append tool-use line (TERM-03)."""
        self._make_tags(buf)
        end = buf.get_end_iter()
        if buf.get_char_count() > 0:
            txt = buf.get_text(buf.get_start_iter(), end, True)
            if not txt.endswith("\n"):
                buf.insert(end, "\n")
                end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, f"  {tool_name.upper()} ", "tool_name")
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, f"{summary}\n", "dim")

    def _append_tool_result(
        self, buf: Gtk.TextBuffer, it: Gtk.TextIter, summary: str, is_error: bool
    ) -> None:
        """Append tool-result line (TERM-04)."""
        self._make_tags(buf)
        end = buf.get_end_iter()
        prefix_tag = "tool_result_err" if is_error else "tool_result_ok"
        prefix = "  FAIL " if is_error else "  DONE "
        buf.insert_with_tags_by_name(end, prefix, prefix_tag)
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, (summary or "") + "\n", "dim")

    def _append_session_marker(self) -> None:
        """Show '✦ new session' marker (TERM-06)."""
        buf = self._textview.get_buffer()
        self._make_tags(buf)
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "  \u2726 new session\n", "accent")
        self._showing_session_marker = True
        self._scroll_to_bottom()

    def _append_help(self, buf: Gtk.TextBuffer, it: Gtk.TextIter) -> None:
        """Append /help text."""
        self._make_tags(buf)
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "  lil agents — slash commands\n", "accent_bold")
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "  /clear  ", "bold")
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "clear chat history\n", "dim")
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "  /copy   ", "bold")
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "copy last response\n", "dim")
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "  /help   ", "bold")
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "show this message\n", "dim")

    def _replay_history(self, messages: List[AgentMessage]) -> None:
        """
        Clear the text buffer and replay session history (POP-06).
        Called when popover is reopened on an existing session.
        """
        buf = self._textview.get_buffer()
        buf.set_text("")
        self._make_tags(buf)
        self._showing_session_marker = False
        self._last_assistant = ""

        for msg in messages:
            end = buf.get_end_iter()
            if msg.role == MessageRole.USER:
                self._append_user_message_raw(buf, msg.text)
            elif msg.role == MessageRole.ASSISTANT:
                self._insert_markdown(buf, buf.get_end_iter(), msg.text + "\n")
                self._last_assistant = msg.text
            elif msg.role == MessageRole.ERROR:
                t = self._effective_theme()
                self._insert_colored(buf, buf.get_end_iter(), msg.text + "\n", t.error)
            elif msg.role == MessageRole.TOOL_USE:
                # "ToolName: summary" format from session history
                parts = msg.text.split(": ", 1)
                tname = parts[0] if parts else "Tool"
                summary = parts[1] if len(parts) > 1 else ""
                self._append_tool_use(buf, buf.get_end_iter(), tname, summary)
            elif msg.role == MessageRole.TOOL_RESULT:
                is_err = msg.text.startswith("ERROR:")
                summary = msg.text[6:].strip() if is_err else msg.text
                self._append_tool_result(buf, buf.get_end_iter(), summary, is_err)

        self._scroll_to_bottom()

    def _append_user_message_raw(self, buf: Gtk.TextBuffer, text: str) -> None:
        """Like _append_user_message but without the extra spacing gap (for replay)."""
        self._make_tags(buf)
        end = buf.get_end_iter()
        if buf.get_char_count() > 0:
            existing = buf.get_text(buf.get_start_iter(), end, True)
            if not existing.endswith("\n"):
                buf.insert(end, "\n")
                end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, "> ", "user_prefix")
        end = buf.get_end_iter()
        buf.insert_with_tags_by_name(end, text + "\n", "user_text")

    # ------------------------------------------------------------------
    # Markdown rendering
    # ------------------------------------------------------------------

    def _insert_markdown(
        self, buf: Gtk.TextBuffer, it: Gtk.TextIter, text: str
    ) -> None:
        """
        Insert text with basic markdown styling into the text buffer.

        Supported:
          # / ## / ###   → accent bold headers
          - / *          → bullet point
          **bold**       → bold primary
          `code`         → inline code (monospace accent on input_bg)
          ```code block``` → code block (monospace on input_bg)
        """
        self._make_tags(buf)
        lines = text.split("\n")
        in_code_block = False
        code_lines: List[str] = []

        for i, line in enumerate(lines):
            suffix = "\n" if i < len(lines) - 1 else ""

            if line.startswith("```"):
                if in_code_block:
                    code_text = "\n".join(code_lines)
                    end = buf.get_end_iter()
                    buf.insert_with_tags_by_name(end, code_text + "\n", "code_block")
                    in_code_block = False
                    code_lines = []
                else:
                    in_code_block = True
                    code_lines = []
                continue

            if in_code_block:
                code_lines.append(line)
                continue

            if line.startswith("### "):
                end = buf.get_end_iter()
                buf.insert_with_tags_by_name(end, line[4:] + suffix, "accent_bold")
            elif line.startswith("## "):
                end = buf.get_end_iter()
                buf.insert_with_tags_by_name(end, line[3:] + suffix, "accent_bold")
            elif line.startswith("# "):
                end = buf.get_end_iter()
                buf.insert_with_tags_by_name(end, line[2:] + suffix, "accent_bold")
            elif line.startswith("- ") or line.startswith("* "):
                end = buf.get_end_iter()
                buf.insert_with_tags_by_name(end, "  \u2022 ", "accent")
                self._insert_inline_markdown(buf, line[2:] + suffix)
            else:
                self._insert_inline_markdown(buf, line + suffix)

        # Flush any unclosed code block
        if in_code_block and code_lines:
            end = buf.get_end_iter()
            buf.insert_with_tags_by_name(end, "\n".join(code_lines) + "\n", "code_block")

    def _insert_inline_markdown(self, buf: Gtk.TextBuffer, text: str) -> None:
        """Insert a single line with inline markdown (bold, code)."""
        self._make_tags(buf)
        i = 0
        while i < len(text):
            # Inline code: `...`
            if text[i] == "`":
                j = text.find("`", i + 1)
                if j > i:
                    code = text[i + 1:j]
                    end = buf.get_end_iter()
                    buf.insert_with_tags_by_name(end, code, "code")
                    i = j + 1
                    continue
            # Bold: **...**
            if text[i:i+2] == "**":
                j = text.find("**", i + 2)
                if j > i:
                    bold_text = text[i + 2:j]
                    end = buf.get_end_iter()
                    buf.insert_with_tags_by_name(end, bold_text, "bold")
                    i = j + 2
                    continue
            # Plain character
            end = buf.get_end_iter()
            buf.insert_with_tags_by_name(end, text[i], "primary")
            i += 1

    def _scroll_to_bottom(self) -> None:
        """Scroll the text view to the end."""
        if self._scroll and self._textview:
            adj = self._scroll.get_vadjustment()
            adj.set_value(adj.get_upper() - adj.get_page_size())

    # ------------------------------------------------------------------
    # Theme refresh
    # ------------------------------------------------------------------

    def _refresh_theme_visuals(self) -> None:
        """Update title label and CSS after theme/char-color change."""
        if self._title_label:
            self._title_label.set_markup(self._provider_markup())
        if self._textview:
            self._apply_textview_css()
        if self._entry:
            self._apply_entry_css()
        if self._drawing_area:
            self._drawing_area.queue_draw()
        self.queue_draw()


# ---------------------------------------------------------------------------
# Cairo helpers
# ---------------------------------------------------------------------------

def _rounded_rect(cr: cairo.Context, x, y, w, h, r) -> None:
    """Full rounded rectangle path."""
    cr.new_sub_path()
    cr.arc(x + w - r, y + r,     r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0,             math.pi / 2)
    cr.arc(x + r,     y + h - r, r, math.pi / 2,   math.pi)
    cr.arc(x + r,     y + r,     r, math.pi,        3 * math.pi / 2)
    cr.close_path()


def _rounded_rect_top(cr: cairo.Context, x, y, w, h, r) -> None:
    """
    Rectangle with rounded top corners only (used for title bar).
    Bottom edge is flush so it connects with the content area.
    """
    cr.move_to(x, y + h)                       # bottom-left
    cr.line_to(x, y + r)                        # up to top-left curve
    cr.arc(x + r,     y + r, r, math.pi,        3 * math.pi / 2)   # top-left
    cr.arc(x + w - r, y + r, r, -math.pi / 2,  0)                  # top-right
    cr.line_to(x + w, y + h)                    # down to bottom-right
    cr.close_path()


# ---------------------------------------------------------------------------
# Helper: tool summary for display
# ---------------------------------------------------------------------------

def _tool_display_summary(tool_name: str, input_: dict) -> str:
    """One-line summary of a tool invocation for the terminal display."""
    key_map = {
        "Bash":  "command",
        "Read":  "file_path",
        "Edit":  "file_path",
        "Write": "file_path",
        "Glob":  "pattern",
        "Grep":  "pattern",
    }
    key = key_map.get(tool_name)
    if key and key in input_:
        val = str(input_[key])
        return val[:80] + ("…" if len(val) > 80 else "")
    if "description" in input_:
        return str(input_["description"])[:80]
    return ", ".join(list(input_.keys())[:3])
