# Plan 02-02 Summary: Animation Engine

## Status: COMPLETE

## What was built

### lil_agents/walk_state.py (new)
Pure-Python walk state machine, no GTK imports.

- `CharacterName` enum: BRUCE, JAZZ
- `WalkPhase` enum: PAUSING, WALKING
- `WalkParams` NamedTuple: accel_start, full_speed_start, decel_start, walk_stop, walk_amount_min/max
- `BRUCE_PARAMS` / `JAZZ_PARAMS`: exact timing constants from Swift source
- `movement_position(t, params, walk_amount)`: piecewise cosine easing
  - Ease-in: `v * d_in * 0.5 * (1 - cos(π*frac))`
  - Cruise: linear at velocity v
  - Ease-out: `v * d_out * 0.5 * (1 - cos(π*(1-frac)))`
- `WalkState` dataclass: full walk→pause→walk cycle with:
  - Direction logic (toward center if near edge, else random)
  - Walk amount chosen randomly from per-character range
  - Frame advance at 24fps
  - `nudge_apart()`: pushes two states apart if gap < min_separation (0.12)

### lil_agents/character_window.py (updated)
- Added `_current_pixbuf` and `_flip_x` attributes
- Added `set_frame(pixbuf, flip_x)` method: stores pixbuf + flip, calls queue_draw()
- Updated `_draw_character()`:
  - Renders GdkPixbuf with `Gdk.cairo_set_source_pixbuf()` + scale transform
  - Horizontal flip via `cr.save()` → `cr.translate(w,0)` → `cr.scale(-1,1)` → `cr.restore()`
  - Falls back to colored rounded rectangle when pixbuf is None
- Added `_round_rect()` module-level helper
- Added `gi.require_version("GdkPixbuf", "2.0")`

### lil_agents/sprite_animator.py (new)
GLib tick callback + frame loading + window update driver.

- `SpriteAnimator(bruce_window, jazz_window, config)`
- `start()` / `stop()`: GLib.timeout_add(41ms) tick lifecycle
- `_load_frames()`: loads PNG frames at display size using `GdkPixbuf.new_from_file_at_scale()`
  - Scales to display_w × display_h at load time (not 1080×1920)
  - Memory: ~22MB per character at "large" size
  - Falls back to empty list → placeholder rendering if frames not extracted
- `_on_tick()`: dt-based, clamped at 100ms, updates both states, nudges apart, renders both windows
- `_update_window()`: selects frame pixbuf, flips if walking_left, calls set_frame(), repositions window

### lil_agents/app.py (updated)
- Imports `SpriteAnimator` and `ensure_assets`
- `__init__`: initializes `_animator = None`, connects "shutdown" signal
- `do_activate()`: calls `ensure_assets()` (non-blocking), creates and starts SpriteAnimator
- `_on_shutdown()`: stops animator
- `quit_app()`: stops animator + hides windows + quits

## Verification results

```
All imports OK
Walk simulation 3000 frames OK (20 random seeds, min_gap=0.1200)
movement_position: correct at t=0, t=6 (cruise), t=100 (clamped)
app integration OK (SpriteAnimator and ensure_assets present in do_activate)
ALL PHASE 2 VERIFICATIONS PASSED
```

## Requirements satisfied
- ANIM-02: Walk state machine with pause/walk cycle (5–12s random pause)
- ANIM-03: Piecewise cosine easing (accel/cruise/decel) matching macOS timing
- ANIM-04: Per-character timing constants (Bruce vs Jazz), direction flip
- ANIM-05: Color tinting preserved via placeholder (pixbuf frames use actual colors from .mov)
- ANIM-06: nudge_apart() enforces 0.12 position unit separation
- ANIM-08: GLib.timeout_add(41ms) tick at ~24fps

## Notes
- App runs with colored-rectangle placeholders until .mov files are extracted
- To extract: copy .mov files to ~/Downloads/lil-agents-assets/ and run `python -m lil_agents.asset_pipeline`
- Frame loading memory: "large" ~22MB/char, "medium" ~12MB/char, "small" ~5MB/char
- Bruce timing: accelStart=3.0, fullSpeedStart=3.75, decelStart=8.0, walkStop=8.5
- Jazz timing:  accelStart=3.9, fullSpeedStart=4.5,  decelStart=8.0, walkStop=8.75
