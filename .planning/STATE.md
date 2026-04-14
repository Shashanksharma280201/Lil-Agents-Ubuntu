---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
status: unknown
stopped_at: Phase 1 planning complete — 01-01-PLAN.md and 01-02-PLAN.md written to .planning/phases/01-window-infrastructure/
last_updated: "2026-04-13T12:52:30.690Z"
progress:
  total_phases: 6
  completed_phases: 0
  total_plans: 2
  completed_plans: 0
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-13)

**Core value:** Two animated characters always visible on the desktop — one click opens a fully agentic AI assistant that does real work on the system, matching the macOS original exactly.
**Current focus:** Phase 01 — window-infrastructure

## Current Position

Phase: 01 (window-infrastructure) — EXECUTING
Plan: 1 of 2

## Phase 1 Plans

| Plan | File | Wave | Status | Objective |
|------|------|------|--------|-----------|
| 01-01 | 01-01-PLAN.md | 1 | Ready | Project scaffold + config.py + shell_env.py + taskbar_geometry.py |
| 01-02 | 01-02-PLAN.md | 2 | Blocked on 01-01 | Transparent character window (GTK3 RGBA + DOCK hint + Cairo + per-pixel hit-test) |

Execute Phase 1: run Plan 01-01 first, then Plan 01-02.

## Performance Metrics

**Velocity:**

- Total plans completed: 0
- Average duration: -
- Total execution time: 0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| - | - | - | - |

**Recent Trend:**

- Last 5 plans: -
- Trend: -

*Updated after each plan completion*

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- All phases: Python + GTK3 + pygame stack — all pre-installed on Ubuntu 22.04, zero new dependencies
- Phase 1: X11-only for v1 — Ubuntu 22.04 defaults to X11; Wayland deferred
- Phase 1: GDK_WINDOW_TYPE_HINT_DOCK for character windows — stays above taskbar, no taskbar entry; test strut reservation with wmctrl early
- Phase 1: Cairo OPERATOR_SOURCE clear mandatory — prevents frame bleed from previous paint
- Phase 1: CSS "window { background-color: rgba(0,0,0,0); }" mandatory alongside set_visual() — GTK theme injects opaque bg without it
- Phase 2: Sprite sheet animation — HEVC transparent video unavailable on Linux; GdkPixbuf + Cairo DrawingArea used
- Phase 3: Claude + Gemini for v1 — other providers deferred to keep scope tight

### Pending Todos

- Execute 01-01-PLAN.md (Wave 1 — no dependencies)
- Execute 01-02-PLAN.md (Wave 2 — depends on 01-01)

### Blockers/Concerns

- Phase 1 (active): Verify DOCK hint does not cause GNOME to reserve screen struts (use `wmctrl -lG` during 01-02 checkpoint); may need to switch to NOTIFICATION hint if struts observed
- Phase 2: Confirm Bruce and Jazz PNG sprite sheets exist in macOS assets (`/tmp/lil-agents/LilAgents/Assets.xcassets/`) before starting; extraction step needed if HEVC video is used instead
- Phase 3: PTY echo behavior — disable echo on slave fd with `termios` before attaching to subprocess to prevent sent JSON appearing in output stream
- Phase 3: Validate exact Claude NDJSON `type` field names against installed binary before writing parser
- Phase 6: Confirm AyatanaAppIndicator3 GIR typelib is installed (`apt install gir1.2-ayatanaappindicator3-0.1`) before planning tray implementation

## Session Continuity

Last session: 2026-04-13
Stopped at: Phase 1 planning complete — 01-01-PLAN.md and 01-02-PLAN.md written to .planning/phases/01-window-infrastructure/
Resume file: None
