"""
sprite_animator.py — Animation driver for lil-agents characters.

Drives sprite animation for Bruce and Jazz. Owns the GLib tick callback,
loads walk frames as GdkPixbuf objects (scaled to display size), and updates
both CharacterWindow instances every tick.

Frame loading is done at display size (not source 1080×1920) to keep memory
usage reasonable:
  - "large"  → 113×200 px per frame → ~91KB RGBA per frame → ~22MB total per char
  - "medium" → 84×150 px              → ~50KB → ~12MB
  - "small"  → 56×100 px              → ~22KB → ~5MB

Usage:
    animator = SpriteAnimator(bruce_window, jazz_window, config)
    animator.start()   # begins GLib tick callback
    # ... app runs ...
    animator.stop()    # removes tick callback (call before app exit)
"""

import time
from pathlib import Path
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GLib, GdkPixbuf

from .walk_state import WalkState, CharacterName, BRUCE_PARAMS, JAZZ_PARAMS
from .asset_pipeline import BRUCE_FRAMES, JAZZ_FRAMES, TOTAL_FRAMES
from .character_window import CHARACTER_SIZES, VIDEO_ASPECT
from .taskbar_geometry import get_taskbar_geometry

# Tick interval in milliseconds (~24fps)
TICK_MS = 41


class SpriteAnimator:
    """
    Drives sprite animation for both characters.

    Owns:
    - GLib timeout tick callback
    - Walk state machines for Bruce and Jazz
    - Loaded GdkPixbuf frame lists (scaled to display size)

    On each tick:
    1. Computes dt (elapsed seconds since last tick)
    2. Updates both WalkState machines
    3. Enforces minimum separation between characters
    4. Pushes current frame + flip flag to each CharacterWindow
    5. Repositions windows based on new position_progress
    """

    def __init__(self, bruce_window, jazz_window, config):
        """
        Args:
            bruce_window: CharacterWindow instance for Bruce
            jazz_window:  CharacterWindow instance for Jazz
            config:       AppConfig (reads character_size)
        """
        self._bruce_win = bruce_window
        self._jazz_win  = jazz_window
        self._config    = config

        # Walk state machines
        self._bruce_state = WalkState(
            CharacterName.BRUCE, BRUCE_PARAMS, position_progress=0.3
        )
        self._jazz_state = WalkState(
            CharacterName.JAZZ, JAZZ_PARAMS, position_progress=0.7
        )

        # Compute display size for frame loading
        size_px   = CHARACTER_SIZES.get(config.character_size, 200)
        self._display_h = size_px
        self._display_w = int(size_px * VIDEO_ASPECT)

        # Load frames scaled to display size (avoids holding 1080×1920 in memory)
        print(f"[sprite_animator] Loading frames at {self._display_w}×{self._display_h}px ...")
        self._bruce_frames = self._load_frames(BRUCE_FRAMES, "bruce")
        self._jazz_frames  = self._load_frames(JAZZ_FRAMES,  "jazz")

        # Tick state
        self._tick_id: int | None = None
        self._last_tick_time: float | None = None

        # Cache taskbar geometry (refreshed on start)
        self._geo = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Begin the GLib animation tick callback."""
        if self._tick_id is not None:
            return  # already running
        self._geo = get_taskbar_geometry()
        self._last_tick_time = time.monotonic()
        self._tick_id = GLib.timeout_add(TICK_MS, self._on_tick)
        print("[sprite_animator] Animation started.")

    def stop(self) -> None:
        """Remove the GLib tick callback."""
        if self._tick_id is not None:
            GLib.source_remove(self._tick_id)
            self._tick_id = None
            print("[sprite_animator] Animation stopped.")

    # ------------------------------------------------------------------
    # Frame loading
    # ------------------------------------------------------------------

    def _load_frames(self, frames_dir: Path, char: str) -> list:
        """
        Load all walk frames for one character at display size.

        Returns list of GdkPixbuf.Pixbuf (len=TOTAL_FRAMES) on success,
        or empty list [] if frames are not extracted yet.

        Frames are loaded at self._display_w × self._display_h to keep
        memory usage proportional to the configured character size.
        """
        pngs = sorted(frames_dir.glob(f"{char}_frame_*.png"))
        if len(pngs) < TOTAL_FRAMES:
            print(
                f"[sprite_animator] {char}: found {len(pngs)}/{TOTAL_FRAMES} frames "
                f"— using placeholder rectangle. "
                f"Run: python -m lil_agents.asset_pipeline to extract."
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
              f"({self._display_w}×{self._display_h}px each).")
        return frames

    # ------------------------------------------------------------------
    # Tick callback
    # ------------------------------------------------------------------

    def _on_tick(self) -> bool:
        """
        Called every TICK_MS milliseconds by GLib.

        Returns True to keep firing, False to stop.
        """
        now = time.monotonic()
        dt = now - self._last_tick_time
        self._last_tick_time = now

        # Clamp dt to prevent large jumps (e.g. after machine sleep)
        dt = min(dt, 0.1)

        # Update walk state machines
        self._bruce_state.update(dt)
        self._jazz_state.update(dt)

        # Enforce minimum separation between characters
        self._bruce_state.nudge_apart(self._jazz_state, min_separation=0.12)

        # Render both characters
        self._update_window(self._bruce_win, self._bruce_state, self._bruce_frames)
        self._update_window(self._jazz_win,  self._jazz_state,  self._jazz_frames)

        return True   # keep ticking

    def _update_window(self, win, state: WalkState, frames: list) -> None:
        """Push the current frame and position to a CharacterWindow."""
        # Select frame pixbuf (None triggers placeholder rectangle in _draw_character)
        pixbuf = frames[state.frame_index % len(frames)] if frames else None

        # Direction: flip when walking left
        flip_x = not state.walking_right

        # Push frame to window (triggers queue_draw)
        win.set_frame(pixbuf, flip_x)

        # Update window position
        win.position_progress = state.position_progress
        if self._geo:
            win.position_above_taskbar(self._geo)
