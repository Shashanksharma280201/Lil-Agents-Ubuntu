"""
walk_state.py — Walk animation state machine for lil-agents characters.

Pure Python, no GTK imports. Computes walk position and frame index
for Bruce and Jazz based on elapsed time. Uses piecewise cosine easing
matching the macOS Swift original (WalkerCharacter.swift movementPosition()).

Usage:
    from lil_agents.walk_state import WalkState, CharacterName, BRUCE_PARAMS, JAZZ_PARAMS

    bruce = WalkState(CharacterName.BRUCE, BRUCE_PARAMS, position_progress=0.3)
    jazz  = WalkState(CharacterName.JAZZ,  JAZZ_PARAMS,  position_progress=0.7)

    # In animation tick (dt = seconds since last tick):
    bruce.update(dt)
    jazz.update(dt)
    bruce.nudge_apart(jazz, min_separation=0.12)

    # Read state:
    bruce.position_progress   # 0.0–1.0 across screen width
    bruce.frame_index          # which walk frame to display (0-indexed)
    bruce.walking_right        # True = moving right
    bruce.is_walking           # True during walk, False while pausing
"""

import math
import random
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import NamedTuple

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

class CharacterName(Enum):
    BRUCE = "bruce"
    JAZZ = "jazz"


class WalkPhase(Enum):
    PAUSING = auto()    # standing still between walks
    WALKING = auto()    # active walk cycle in progress


class WalkParams(NamedTuple):
    """Per-character timing constants (from WalkerCharacter.swift)."""
    accel_start: float       # seconds: when acceleration begins in walk cycle
    full_speed_start: float  # seconds: when full speed reached
    decel_start: float       # seconds: when deceleration begins
    walk_stop: float         # seconds: total walk cycle duration
    walk_amount_min: float   # min fraction of screen width per walk
    walk_amount_max: float   # max fraction of screen width per walk


# ---------------------------------------------------------------------------
# Per-character constants (exact values from Swift source)
# ---------------------------------------------------------------------------

BRUCE_PARAMS = WalkParams(
    accel_start=3.0,
    full_speed_start=3.75,
    decel_start=8.0,
    walk_stop=8.5,
    walk_amount_min=0.40,
    walk_amount_max=0.65,
)

JAZZ_PARAMS = WalkParams(
    accel_start=3.9,
    full_speed_start=4.5,
    decel_start=8.0,
    walk_stop=8.75,
    walk_amount_min=0.35,
    walk_amount_max=0.60,
)

PAUSE_MIN = 5.0    # seconds between walks (minimum)
PAUSE_MAX = 12.0   # seconds between walks (maximum)
WALK_FPS  = 24     # source video framerate
TOTAL_FRAMES = 241 # total frames in walk animation


# ---------------------------------------------------------------------------
# Easing math
# ---------------------------------------------------------------------------

def movement_position(t: float, params: WalkParams, walk_amount: float) -> float:
    """
    Returns fractional position offset [0.0, walk_amount] for time t (seconds)
    into the walk cycle. Uses piecewise cosine easing matching the macOS original.

    The walk curve has three phases:
      1. Accel (ease-in):  t in [accel_start, full_speed_start]
      2. Cruise (linear):  t in [full_speed_start, decel_start]
      3. Decel (ease-out): t in [decel_start, walk_stop]

    Velocity at full speed (v) is derived so that total displacement equals walk_amount.
    Each ease phase covers half its duration's worth of distance (trapezoid integration).

    Args:
        t:           seconds elapsed since walk started
        params:      per-character WalkParams
        walk_amount: fraction of screen width to traverse this walk cycle
    """
    p = params
    d_in  = p.full_speed_start - p.accel_start    # accel phase duration
    d_lin = p.decel_start - p.full_speed_start     # cruise phase duration
    d_out = p.walk_stop - p.decel_start            # decel phase duration

    # Velocity at full speed: total integral must equal walk_amount
    #   accel contributes (d_in/2)*v, cruise d_lin*v, decel (d_out/2)*v
    v = walk_amount / (d_in / 2.0 + d_lin + d_out / 2.0)

    if t <= p.accel_start:
        return 0.0

    elif t <= p.full_speed_start:
        frac = (t - p.accel_start) / d_in       # 0→1 during accel
        # Cosine ease-in: ∫₀ᶠ sin(π·x) dx normalized
        # Equivalent: displacement = v * d_in * 0.5 * (1 - cos(π*frac))
        return v * d_in * 0.5 * (1.0 - math.cos(math.pi * frac))

    elif t <= p.decel_start:
        pos_at_full = v * d_in * 0.5             # position at end of accel phase
        return pos_at_full + v * (t - p.full_speed_start)

    elif t <= p.walk_stop:
        pos_at_decel = v * d_in * 0.5 + v * d_lin  # position at start of decel
        frac = (t - p.decel_start) / d_out          # 0→1 during decel
        # Cosine ease-out: complement of ease-in (speed 1→0)
        # ∫₀ᶠ sin(π·(1-x)) dx normalized = 0.5*(1 - cos(π*(1-frac)))
        return pos_at_decel + v * d_out * 0.5 * (1.0 - math.cos(math.pi * (1.0 - frac)))

    else:
        return walk_amount


# ---------------------------------------------------------------------------
# Walk state machine
# ---------------------------------------------------------------------------

@dataclass
class WalkState:
    """
    Stateful walk controller for one character.

    Call update(dt) every animation frame with elapsed seconds.
    Read position_progress, frame_index, walking_right, is_walking to drive rendering.

    After updating both characters, call nudge_apart() to enforce separation.
    """
    name: CharacterName
    params: WalkParams
    position_progress: float = 0.5    # 0.0=left edge, 1.0=right edge of screen

    # Public read attributes (updated by update())
    frame_index: int = 0              # which walk frame to display (0-indexed)
    walking_right: bool = True        # direction of current or last walk
    is_walking: bool = False          # True during walk cycle, False while pausing

    # Internal state
    _phase: WalkPhase = field(default=WalkPhase.PAUSING, init=False)
    _phase_elapsed: float = field(default=0.0, init=False)   # seconds in current phase
    _pause_duration: float = field(default=0.0, init=False)
    _walk_amount: float = field(default=0.0, init=False)      # this walk's screen fraction
    _walk_start_pos: float = field(default=0.5, init=False)   # position_progress at walk start
    _frame_time: float = field(default=0.0, init=False)       # accumulated for frame advance

    def __post_init__(self):
        # Start with a short random pause so Bruce and Jazz don't start in sync
        self._pause_duration = random.uniform(PAUSE_MIN * 0.1, PAUSE_MIN * 0.5)
        self._phase = WalkPhase.PAUSING
        self._phase_elapsed = 0.0
        self._walk_start_pos = self.position_progress

    def update(self, dt: float) -> None:
        """Advance state by dt seconds (called on every animation tick)."""
        self._phase_elapsed += dt

        if self._phase == WalkPhase.PAUSING:
            self._update_pause()
        else:
            self._update_walk(dt)

    def _update_pause(self) -> None:
        self.is_walking = False
        if self._phase_elapsed >= self._pause_duration:
            self._start_walk()

    def _start_walk(self) -> None:
        """Choose direction and walk amount; transition to WALKING phase."""
        # Walk toward center if near an edge, otherwise random direction
        if self.position_progress < 0.2:
            self.walking_right = True
        elif self.position_progress > 0.8:
            self.walking_right = False
        else:
            self.walking_right = random.random() > 0.5

        self._walk_amount = random.uniform(
            self.params.walk_amount_min, self.params.walk_amount_max
        )
        self._walk_start_pos = self.position_progress
        self._phase = WalkPhase.WALKING
        self._phase_elapsed = 0.0
        self._frame_time = 0.0
        self.is_walking = True

    def _update_walk(self, dt: float) -> None:
        t = self._phase_elapsed   # seconds into this walk cycle

        # Compute fractional displacement from walk start
        offset = movement_position(t, self.params, self._walk_amount)

        # Apply direction
        if self.walking_right:
            new_pos = self._walk_start_pos + offset
        else:
            new_pos = self._walk_start_pos - offset

        # Clamp to screen bounds (leave 5% margin on each edge)
        self.position_progress = max(0.05, min(0.95, new_pos))

        # Advance walk frame at WALK_FPS
        self._frame_time += dt
        frames_to_advance = int(self._frame_time * WALK_FPS)
        if frames_to_advance > 0:
            self.frame_index = (self.frame_index + frames_to_advance) % TOTAL_FRAMES
            self._frame_time -= frames_to_advance / WALK_FPS

        # Check if walk cycle complete
        if t >= self.params.walk_stop:
            self._phase = WalkPhase.PAUSING
            self._phase_elapsed = 0.0
            self._pause_duration = random.uniform(PAUSE_MIN, PAUSE_MAX)
            self.is_walking = False

    def nudge_apart(self, other: "WalkState", min_separation: float = 0.12) -> None:
        """
        Push two characters apart if they are closer than min_separation.

        Called by the animation controller after both update() calls.
        Only adjusts position_progress — does not alter walk direction or phase.

        Args:
            other:          the other character's WalkState
            min_separation: minimum allowed gap in position_progress units (0.0–1.0)
        """
        gap = self.position_progress - other.position_progress
        if abs(gap) < min_separation:
            # Target: self is to the right of other (or equal → push right)
            if gap >= 0:
                center = (self.position_progress + other.position_progress) / 2.0
                self.position_progress  = min(0.95, center + min_separation / 2.0)
                other.position_progress = max(0.05, center - min_separation / 2.0)
                # If clamping prevented full separation, push the unclamped side further
                actual_gap = self.position_progress - other.position_progress
                if actual_gap < min_separation:
                    if self.position_progress >= 0.95:
                        other.position_progress = self.position_progress - min_separation
                    else:
                        self.position_progress = other.position_progress + min_separation
            else:
                center = (self.position_progress + other.position_progress) / 2.0
                other.position_progress = min(0.95, center + min_separation / 2.0)
                self.position_progress  = max(0.05, center - min_separation / 2.0)
                # If clamping prevented full separation, push the unclamped side further
                actual_gap = other.position_progress - self.position_progress
                if actual_gap < min_separation:
                    if other.position_progress >= 0.95:
                        self.position_progress = other.position_progress - min_separation
                    else:
                        other.position_progress = self.position_progress + min_separation
