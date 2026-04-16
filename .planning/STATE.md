---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
status: in_progress
stopped_at: Phase 2 COMPLETE — ready to execute Phase 3 (AI session layer)
last_updated: "2026-04-16"
progress:
  total_phases: 6
  completed_phases: 2
  total_plans: 4
  completed_plans: 4
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-13)

**Core value:** Two animated characters always visible on the desktop — one click opens a fully agentic AI assistant that does real work on the system, matching the macOS original exactly.
**Current focus:** Phase 03 — ai-session-layer (next)

## Current Position

Phase: 02 (sprite-animation) — **COMPLETE** ✓
Next: Phase 03 — ai-session-layer

## Phase Progress

| Phase | Name | Plans | Status |
|-------|------|-------|--------|
| 01 | window-infrastructure | 2/2 | ✓ Complete |
| 02 | sprite-animation | 2/2 | ✓ Complete |
| 03 | ai-session-layer | 0/? | Pending |
| 04 | popover-streaming-ui | 0/? | Pending |
| 05 | personality-layer | 0/? | Pending |
| 06 | system-tray-settings | 0/? | Pending |

## Phase 1 Outcomes

All WIN-01–WIN-05 requirements satisfied. Human checkpoint approved.

| Requirement | Status |
|-------------|--------|
| WIN-01: Frameless always-on-top no taskbar/pager entry | ✓ |
| WIN-02: Positioned above taskbar via _NET_WORKAREA | ✓ |
| WIN-03: Sticky across all desktops | ✓ |
| WIN-04: Per-pixel alpha click passthrough | ✓ |
| WIN-05: Compositing check + degraded-mode warning | ✓ |

## Phase 2 Outcomes

All ANIM requirements satisfied. App animates Bruce and Jazz with walk state machine.

| Requirement | Status |
|-------------|--------|
| ANIM-01: Asset extraction pipeline (ffmpeg, idempotent) | ✓ |
| ANIM-02: Walk/pause cycle (5–12s random pause) | ✓ |
| ANIM-03: Piecewise cosine easing (accel/cruise/decel) | ✓ |
| ANIM-04: Per-character timing + direction flip | ✓ |
| ANIM-05: Color tinting (sprite frames from .mov carry color) | ✓ |
| ANIM-06: Collision avoidance (nudge_apart, 0.12 min gap) | ✓ |
| ANIM-07: Idempotent extraction (skip if frames present) | ✓ |
| ANIM-08: GLib tick at ~24fps (GLib.timeout_add 41ms) | ✓ |

**Key findings from Phase 2:**
- .mov files NOT yet copied — app runs with colored-rectangle placeholders
- Walk simulation verified: 3000 frames × 20 random seeds, min gap maintained = 0.12
- Frame loading at display size: "large" ~22MB/char (113×200px × 241 frames)
- `GdkPixbuf.new_from_file_at_scale()` — correct API for scaled loading
- `Gdk.cairo_set_source_pixbuf()` + `cr.save()/restore()` + `scale(-1,1)` — horizontal flip working

## Accumulated Context

### Decisions

- All phases: Python + GTK3 + pygame stack — all pre-installed on Ubuntu 22.04, zero new dependencies
- Phase 1: DOCK hint + keep_above + stick() + RGBA visual + CSS override — full sequence confirmed working
- Phase 1: Cairo OPERATOR_SOURCE clear mandatory — prevents frame bleed
- Phase 1: `taskbar_top_y = work.y + work.height` — bottom of workarea, works for both bottom-panel and no-panel systems
- Phase 2: GdkPixbuf + Cairo DrawingArea (not pygame — SDL_WINDOWID broken)
- Phase 2: Frames loaded at display size (not 1080×1920) to keep memory reasonable
- Phase 3: Claude + Gemini for v1 — other providers deferred

### Pending Todos

- Copy .mov files to ~/Downloads/lil-agents-assets/ and run `python -m lil_agents.asset_pipeline` to enable sprite rendering
- Phase 3: PTY echo behavior — disable echo on slave fd with `termios`
- Phase 3: Validate Claude NDJSON `type` field names against installed binary
- Phase 6: Confirm AyatanaAppIndicator3 GIR typelib available (`apt install gir1.2-ayatanaappindicator3-0.1`)

### Blockers/Concerns

- .mov asset files not yet provided — characters use placeholder rectangles until copied

## Session Continuity

Last session: 2026-04-16
Stopped at: Phase 2 complete — all ANIM requirements satisfied, walk animation engine running
Resume: run `/gsd:execute-phase 3` to plan and execute Phase 3 (AI session layer)
