"""
sprite_animator.py — Animation driver for lil-agents characters.

Drives sprite animation for Ali and Adi. Owns the GTK tick callback
(add_tick_callback — display-sync, no timer drift), loads walk frames and
the idle hang frame as GdkPixbuf objects, and updates both CharacterWindow
instances every display frame.

Frame loading is done at display size (not source 1080×1920) to keep memory
usage reasonable:
  - "large"  → 113×200 px per frame → ~91KB RGBA per frame → ~22MB total per char
  - "medium" → 84×150 px              → ~50KB → ~12MB
  - "small"  → 56×100 px              → ~22KB → ~5MB

Usage:
    animator = SpriteAnimator(ali_window, adi_window, config)
    animator.start()   # begins display-sync tick callback
    # ... app runs ...
    animator.stop()    # removes tick callback (call before app exit)
"""

from pathlib import Path
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GLib, GdkPixbuf

from .walk_state import WalkState, CharacterName, ALI_PARAMS, ADI_PARAMS
from .asset_pipeline import ALI_FRAMES, ADI_FRAMES, IDLE_DIR, TOTAL_FRAMES
from .character_window import CHARACTER_SIZES, VIDEO_ASPECT
from .taskbar_geometry import get_taskbar_geometry


class SpriteAnimator:
    """
    Drives sprite animation for both characters.

    Uses Gtk.Widget.add_tick_callback() for display-sync animation —
    fires before each composited frame, eliminating timer drift and tearing.

    On each tick:
    1. Computes dt from Gdk.FrameClock.get_frame_time() (microsecond precision)
    2. Updates both WalkState machines
    3. Enforces minimum separation between characters
    4. Pushes current frame + flip flag to each CharacterWindow
       - Walking  → walk frame at state.frame_index
       - Pausing  → idle hang frame (ali-hang.png)
    5. Repositions windows only when position actually changed
    """

    def __init__(self, ali_window, adi_window, config):
        """
        Args:
            ali_window: CharacterWindow instance for Ali
            adi_window: CharacterWindow instance for Adi
            config:     AppConfig (reads character_size)
        """
        self._ali_win = ali_window
        self._adi_win = adi_window
        self._config  = config

        # Walk state machines
        self._ali_state = WalkState(
            CharacterName.ALI, ALI_PARAMS, position_progress=0.3
        )
        self._adi_state = WalkState(
            CharacterName.ADI, ADI_PARAMS, position_progress=0.7
        )

        # Compute display size for frame loading
        size_px         = CHARACTER_SIZES.get(config.character_size, 200)
        self._display_h = size_px
        self._display_w = int(size_px * VIDEO_ASPECT)

        # Load walk frames and idle frame scaled to display size
        print(f"[sprite_animator] Loading frames at {self._display_w}×{self._display_h}px ...")
        self._ali_frames  = self._load_frames(ALI_FRAMES, "ali")
        self._adi_frames  = self._load_frames(ADI_FRAMES, "adi")
        self._idle_pixbuf = self._load_idle()

        # Tick callback state (add_tick_callback, display-sync)
        self._tick_id         = None    # callback id returned by add_tick_callback
        self._last_frame_time = None    # Gdk.FrameClock time in µs

        # Cached taskbar geometry and last-known positions (avoids redundant move())
        self._geo          = None
        self._ali_last_pos = None
        self._adi_last_pos = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self) -> None:
        """
        Begin the display-sync tick callback via add_tick_callback.

        Attaches to ali_window's DrawingArea so the callback fires in lock-step
        with the display refresh rate — no timer drift, no tearing.
        """
        if self._tick_id is not None:
            return
        self._geo = get_taskbar_geometry()
        self._last_frame_time = None   # reset; set on first tick
        # attach to the drawing area widget (must be shown before calling this)
        self._tick_id = self._ali_win._drawing_area.add_tick_callback(self._on_tick)
        print("[sprite_animator] Animation started (display-sync).")

    def stop(self) -> None:
        """Remove the tick callback."""
        if self._tick_id is not None:
            self._ali_win._drawing_area.remove_tick_callback(self._tick_id)
            self._tick_id = None
            print("[sprite_animator] Animation stopped.")

    # ------------------------------------------------------------------
    # Frame loading
    # ------------------------------------------------------------------

    def _load_frames(self, frames_dir: Path, char: str) -> list:
        """
        Load all walk frames for one character at display size.
        Returns list of GdkPixbuf.Pixbuf or [] if not extracted.
        """
        pngs = sorted(frames_dir.glob(f"{char}_frame_*.png"))
        if len(pngs) < TOTAL_FRAMES:
            print(
                f"[sprite_animator] {char}: {len(pngs)}/{TOTAL_FRAMES} frames found"
                f" — placeholder mode. Run: python -m lil_agents.asset_pipeline"
            )
            return []

        frames = []
        for p in pngs[:TOTAL_FRAMES]:
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    str(p),
                    width=self._display_w,
                    height=self._display_h,
                    preserve_aspect_ratio=False,
                )
                frames.append(pb)
            except Exception as e:
                print(f"[sprite_animator] Failed to load {p.name}: {e}")
                return []

        print(f"[sprite_animator] Loaded {len(frames)} frames for {char.title()} "
              f"({self._display_w}×{self._display_h}px).")
        return frames

    def _load_idle(self):
        """
        Load the idle hang frame (ali-hang.png), scaled to display size.
        The idle image is portrait 880×1252 RGBA — scale to display dimensions.
        Returns GdkPixbuf.Pixbuf or None.
        """
        idle_path = IDLE_DIR / "ali-hang.png"
        if not idle_path.exists():
            print("[sprite_animator] Idle frame not found — pausing will reuse last walk frame.")
            return None
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                str(idle_path),
                width=self._display_w,
                height=self._display_h,
                preserve_aspect_ratio=False,
            )
            print(f"[sprite_animator] Loaded idle frame ({self._display_w}×{self._display_h}px).")
            return pb
        except Exception as e:
            print(f"[sprite_animator] Failed to load idle frame: {e}")
            return None

    # ------------------------------------------------------------------
    # Tick callback (display-sync via add_tick_callback)
    # ------------------------------------------------------------------

    def _on_tick(self, widget, frame_clock) -> bool:
        """
        Called by GTK before each display frame.

        Uses frame_clock.get_frame_time() (microseconds, monotonic) for
        precise dt — immune to system load spikes that affect GLib timers.

        Returns GLib.SOURCE_CONTINUE to keep firing.
        """
        frame_time_us = frame_clock.get_frame_time()   # microseconds

        if self._last_frame_time is None:
            # First tick — no dt yet, just record time and skip logic
            self._last_frame_time = frame_time_us
            return GLib.SOURCE_CONTINUE

        dt = (frame_time_us - self._last_frame_time) / 1_000_000.0   # → seconds
        self._last_frame_time = frame_time_us

        # Clamp: ignore huge dt after sleep/suspend
        dt = min(dt, 0.1)

        # Update walk state machines
        self._ali_state.update(dt)
        self._adi_state.update(dt)

        # Enforce minimum separation between characters
        self._ali_state.nudge_apart(self._adi_state, min_separation=0.12)

        # Render both characters
        self._update_window(self._ali_win, self._ali_state, self._ali_frames, "ali")
        self._update_window(self._adi_win, self._adi_state, self._adi_frames, "adi")

        return GLib.SOURCE_CONTINUE

    def _update_window(self, win, state: WalkState, frames: list, char: str) -> None:
        """
        Push the current frame and position to a CharacterWindow.

        Frame selection:
        - Walking  → walk frame at state.frame_index
        - Pausing  → idle hang frame (if loaded), else last walk frame
        """
        if state.is_walking:
            pixbuf = frames[state.frame_index % len(frames)] if frames else None
        else:
            # Pausing: show idle hang frame so character looks alive, not frozen
            if self._idle_pixbuf is not None:
                pixbuf = self._idle_pixbuf
            else:
                pixbuf = frames[state.frame_index % len(frames)] if frames else None

        # Direction: mirror horizontally when walking (or last-walked) left
        flip_x = not state.walking_right

        # During pause, face toward the center of the screen
        if not state.is_walking:
            flip_x = state.position_progress > 0.5   # True = facing left = toward center

        win.set_frame(pixbuf, flip_x)

        # Reposition window only when position changed (avoids redundant WM calls)
        new_pos = round(state.position_progress, 4)
        last_pos = self._ali_last_pos if char == "ali" else self._adi_last_pos
        if new_pos != last_pos and self._geo:
            win.position_progress = state.position_progress
            win.position_above_taskbar(self._geo)
            if char == "ali":
                self._ali_last_pos = new_pos
            else:
                self._adi_last_pos = new_pos
