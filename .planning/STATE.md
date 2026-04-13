# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-13)

**Core value:** Two animated characters always visible on the desktop — one click opens a fully agentic AI assistant that does real work on the system, matching the macOS original exactly.
**Current focus:** Phase 1 — Window Infrastructure

## Current Position

Phase: 1 of 6 (Window Infrastructure)
Plan: 0 of TBD in current phase
Status: Ready to plan
Last activity: 2026-04-13 — Roadmap created; all 6 phases derived from requirements and research

Progress: [░░░░░░░░░░] 0%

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
- Phase 2: Sprite sheet animation — HEVC transparent video unavailable on Linux; GdkPixbuf + Cairo DrawingArea used
- Phase 3: Claude + Gemini for v1 — other providers deferred to keep scope tight

### Pending Todos

None yet.

### Blockers/Concerns

- Phase 1: Verify DOCK hint does not cause GNOME to reserve screen struts (use `wmctrl -lG` early); may need to switch to NOTIFICATION hint
- Phase 2: Confirm Bruce and Jazz PNG sprite sheets exist in macOS assets (`/tmp/lil-agents/LilAgents/Assets.xcassets/`) before starting; extraction step needed if HEVC video is used instead
- Phase 3: PTY echo behavior — disable echo on slave fd with `termios` before attaching to subprocess to prevent sent JSON appearing in output stream
- Phase 3: Validate exact Claude NDJSON `type` field names against installed binary before writing parser
- Phase 6: Confirm AyatanaAppIndicator3 GIR typelib is installed (`apt install gir1.2-ayatanaappindicator3-0.1`) before planning tray implementation

## Session Continuity

Last session: 2026-04-13
Stopped at: Roadmap created — all 6 phases written to ROADMAP.md; ready to plan Phase 1
Resume file: None
