"""
app.py — Gtk.Application entry point for lil-agents.

Creates two CharacterWindows (Ali and Adi), positions them above the GNOME
taskbar, and runs the GTK main loop.

Phase 1: transparent colored rectangles above the taskbar.
Phase 2: sprite animation via SpriteAnimator (walk state + GLib tick callback).
Phase 3: AI session layer (ClaudeSession / GeminiSession).
Phase 4: ChatPopover — themed 420×310 chat window, streaming terminal,
         history replay, slash commands.
Phase 5: BubbleWindow — thinking phrases + completion bubbles + sounds.
Phase 6: TrayIcon — AyatanaAppIndicator3 menu, onboarding.
"""
import sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gio, GLib

from lil_agents.character_window import CharacterWindow
from lil_agents.taskbar_geometry import get_taskbar_geometry, is_compositing_active
from lil_agents.config import load as load_config, save as save_config
from lil_agents.sprite_animator import SpriteAnimator
from lil_agents.asset_pipeline import ensure_assets
from lil_agents.agent_session import AgentProvider, AgentSession, detect_providers
from lil_agents.chat_popover import ChatPopover
from lil_agents.bubble_window import BubbleWindow
from lil_agents.sound_player import SoundPlayer
from lil_agents.tray_icon import TrayIcon

# Character colors (green for Ali, orange for Adi)
ALI_COLOR = (0.4, 0.72, 0.55, 0.9)   # green
ADI_COLOR = (1.0, 0.40, 0.0,  0.9)   # orange

# Onboarding delay (seconds) — "hi!" bubble appears after this
ONBOARDING_DELAY = 2.0


class LilAgentsApp(Gtk.Application):
    """
    Top-level application. Manages the two character windows, chat popover,
    speech bubbles, AI sessions, tray icon, and app lifecycle.
    """

    def __init__(self):
        super().__init__(
            application_id="com.lil-agents.app",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self.ali_window    = None
        self.adi_window    = None
        self._config       = load_config()
        self._animator     = None
        self._popover      = None
        self._providers    = {}
        self._ali_session  = None
        self._adi_session  = None
        self._active_char  = None

        # Phase 5
        self._ali_bubble   = None
        self._adi_bubble   = None
        self._sound_player = SoundPlayer()
        self._sound_player.enabled = self._config.sounds_enabled

        # Phase 6
        self._tray         = None

        self.connect("shutdown", self._on_shutdown)

    def do_activate(self):
        if not is_compositing_active():
            print(
                "WARNING: No compositor detected. Transparent windows require a compositor.\n"
                "On Ubuntu 22.04 GNOME + X11, Mutter provides compositing by default.\n"
                "Characters will appear with solid (opaque) backgrounds in degraded mode.",
                file=sys.stderr,
            )

        size = self._config.character_size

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

        # Show only if config says visible
        if self._config.ali_visible:
            self.ali_window.show_and_position()
        if self._config.adi_visible:
            self.adi_window.show_and_position()

        self.add_window(self.ali_window)
        self.add_window(self.adi_window)
        self.ali_window.connect("delete-event", self._on_window_delete)
        self.adi_window.connect("delete-event", self._on_window_delete)

        # Phase 2: sprite animation
        asset_status = ensure_assets()
        if not asset_status["all_ok"]:
            print(
                "[app] Sprite frames not yet extracted — characters will use "
                "placeholder rectangles.\n"
                "[app] To extract frames: python -m lil_agents.asset_pipeline"
            )
        self._animator = SpriteAnimator(
            ali_window=self.ali_window,
            adi_window=self.adi_window,
            config=self._config,
        )
        self._animator.start()

        # Phase 3: detect providers and create sessions
        self._providers = detect_providers()
        default_prov = self._config.default_provider
        if not self._providers.get(default_prov, False):
            for p, avail in self._providers.items():
                if avail:
                    default_prov = p
                    break

        self._ali_session = AgentProvider(default_prov).create_session()
        self._adi_session = AgentProvider(default_prov).create_session()
        self._wire_session_callbacks(self._ali_session, "ali")
        self._wire_session_callbacks(self._adi_session, "adi")
        self._ali_session.start()
        self._adi_session.start()

        # Phase 4: chat popover
        self._popover = ChatPopover(
            theme_name=self._config.theme,
            providers=self._providers,
            on_provider_changed=self._on_provider_changed,
        )
        self.add_window(self._popover)

        # Phase 5: speech bubbles
        self._ali_bubble = BubbleWindow(
            char_window=self.ali_window,
            theme_name=self._config.theme,
            char_color=ALI_COLOR[:3] + (1.0,),
        )
        self._adi_bubble = BubbleWindow(
            char_window=self.adi_window,
            theme_name=self._config.theme,
            char_color=ADI_COLOR[:3] + (1.0,),
        )
        self.add_window(self._ali_bubble)
        self.add_window(self._adi_bubble)

        # Wire character click → open/close popover
        self.ali_window.on_click = self._on_ali_clicked
        self.adi_window.on_click = self._on_adi_clicked

        # Phase 6: system tray icon
        self._tray = TrayIcon(
            app=self,
            providers=self._providers,
            config=self._config,
        )

        # Phase 6: first-run onboarding (ONB-01)
        if not self._config.onboarding_complete:
            GLib.timeout_add(
                int(ONBOARDING_DELAY * 1000),
                self._trigger_onboarding,
            )

        geo = get_taskbar_geometry()
        print(
            f"lil-agents: Ali and Adi are live above the taskbar "
            f"(y={geo.taskbar_top_y}, height={geo.taskbar_height}px). "
            f"Ctrl+C to quit."
        )

    # ------------------------------------------------------------------
    # Onboarding (ONB-01–03)
    # ------------------------------------------------------------------

    def _trigger_onboarding(self) -> bool:
        """
        Show 'hi!' bubble above Ali after a 2s delay on first run.
        Clicking Ali opens the welcome popover.
        The bubble stays visible until clicked (stays until popover opens).
        """
        if self._ali_bubble and self.ali_window.get_visible():
            self._ali_bubble.show_completion("hi!")
            # Bubble stays indefinitely — cancelled when popover opens

        # Override Ali's click handler temporarily to open welcome popover
        _orig_click = self.ali_window.on_click

        def _onboarding_click(char_window):
            # Complete onboarding
            self._config.onboarding_complete = True
            save_config(self._config)
            # Restore normal click handler
            char_window.on_click = _orig_click
            # Open popover normally
            if _orig_click:
                _orig_click(char_window)

        self.ali_window.on_click = _onboarding_click
        return False   # don't repeat GLib timer

    # ------------------------------------------------------------------
    # Session callback wiring (Phase 5)
    # ------------------------------------------------------------------

    def _wire_session_callbacks(self, session: AgentSession, who: str) -> None:
        """Attach bubble + sound callbacks to a session."""
        def on_text(text: str) -> None:
            bubble = self._ali_bubble if who == "ali" else self._adi_bubble
            char_w = self.ali_window if who == "ali" else self.adi_window
            if not (self._popover and self._popover.is_open()
                    and self._active_char is char_w):
                if bubble and not bubble._cycling:
                    bubble.start_thinking()

        def on_turn_complete() -> None:
            bubble = self._ali_bubble if who == "ali" else self._adi_bubble
            char_w = self.ali_window if who == "ali" else self.adi_window
            if bubble:
                bubble.stop_thinking()
                if not (self._popover and self._popover.is_open()
                        and self._active_char is char_w):
                    bubble.show_completion("done!")
            self._sound_player.play_completion()

        def on_error(msg: str) -> None:
            bubble = self._ali_bubble if who == "ali" else self._adi_bubble
            if bubble:
                bubble.stop_thinking()

        session.on_text          = on_text
        session.on_turn_complete = on_turn_complete
        session.on_error         = on_error

    # ------------------------------------------------------------------
    # Character click handlers
    # ------------------------------------------------------------------

    def _on_ali_clicked(self, char_window: CharacterWindow) -> None:
        self._toggle_popover(char_window, self._ali_session, "ali", ALI_COLOR)

    def _on_adi_clicked(self, char_window: CharacterWindow) -> None:
        self._toggle_popover(char_window, self._adi_session, "adi", ADI_COLOR)

    def _toggle_popover(self, char_window, session, who: str, char_color) -> None:
        if self._popover is None:
            return

        prov_name = self._config.default_provider

        if self._popover.is_open() and self._active_char is char_window:
            # Same character clicked again — close
            self._popover.close()
            self._active_char = None
            if session.is_busy:
                bubble = self._ali_bubble if who == "ali" else self._adi_bubble
                if bubble:
                    bubble.start_thinking()
            return

        # Stop thinking bubble while popover is open
        bubble = self._ali_bubble if who == "ali" else self._adi_bubble
        if bubble:
            bubble.stop_thinking()

        self._active_char = char_window
        self._popover.set_session(
            session,
            provider_name=prov_name,
            char_color=char_color[:3] + (1.0,),
        )
        self._popover.open_for_character(char_window)

    # ------------------------------------------------------------------
    # Provider switching
    # ------------------------------------------------------------------

    def _on_provider_changed(self, new_provider: str) -> None:
        if not self._providers.get(new_provider, False):
            return

        self._config.default_provider = new_provider
        save_config(self._config)

        if self._ali_session:
            self._ali_session.terminate()
        if self._adi_session:
            self._adi_session.terminate()

        self._ali_session = AgentProvider(new_provider).create_session()
        self._adi_session = AgentProvider(new_provider).create_session()
        self._wire_session_callbacks(self._ali_session, "ali")
        self._wire_session_callbacks(self._adi_session, "adi")
        self._ali_session.start()
        self._adi_session.start()

        if self._popover and self._popover.is_open():
            if self._active_char is self.ali_window:
                self._popover.set_session(
                    self._ali_session,
                    provider_name=new_provider,
                    char_color=ALI_COLOR[:3] + (1.0,),
                )
            elif self._active_char is self.adi_window:
                self._popover.set_session(
                    self._adi_session,
                    provider_name=new_provider,
                    char_color=ADI_COLOR[:3] + (1.0,),
                )

        print(f"[app] Switched provider to {new_provider}")

    # ------------------------------------------------------------------
    # Tray hooks
    # ------------------------------------------------------------------

    def set_theme(self, theme_name: str) -> None:
        self._config.theme = theme_name
        save_config(self._config)
        if self._popover:
            self._popover.set_theme(theme_name)
        if self._ali_bubble:
            self._ali_bubble.set_theme(theme_name)
        if self._adi_bubble:
            self._adi_bubble.set_theme(theme_name)

    def set_character_size(self, size: str) -> None:
        self._config.character_size = size
        save_config(self._config)
        if self.ali_window:
            self.ali_window.update_size(size)
        if self.adi_window:
            self.adi_window.update_size(size)

    def set_character_visible(self, name: str, visible: bool) -> None:
        if name == "ali":
            self._config.ali_visible = visible
            if self.ali_window:
                if visible:
                    self.ali_window.show_all()
                else:
                    self.ali_window.hide()
        elif name == "adi":
            self._config.adi_visible = visible
            if self.adi_window:
                if visible:
                    self.adi_window.show_all()
                else:
                    self.adi_window.hide()
        save_config(self._config)

    def set_sounds_enabled(self, enabled: bool) -> None:
        self._config.sounds_enabled = enabled
        save_config(self._config)
        self._sound_player.enabled = enabled

    # ------------------------------------------------------------------
    # GTK lifecycle
    # ------------------------------------------------------------------

    def _on_window_delete(self, window, event):
        return True

    def _on_shutdown(self, app):
        if self._animator is not None:
            self._animator.stop()
        if self._ali_session:
            self._ali_session.terminate()
        if self._adi_session:
            self._adi_session.terminate()

    def quit_app(self):
        if self._animator is not None:
            self._animator.stop()
        if self._ali_session:
            self._ali_session.terminate()
        if self._adi_session:
            self._adi_session.terminate()
        for w in [self.ali_window, self.adi_window,
                  self._ali_bubble, self._adi_bubble, self._popover]:
            if w:
                w.hide()
        self.quit()
