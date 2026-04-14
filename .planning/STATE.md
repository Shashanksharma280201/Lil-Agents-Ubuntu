---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
status: in_progress
stopped_at: Phase 1 COMPLETE — ready to execute Phase 2 (sprite animation)
last_updated: "2026-04-14"
progress:
  total_phases: 6
  completed_phases: 1
  total_plans: 2
  completed_plans: 2
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-13)

**Core value:** Two animated characters always visible on the desktop — one click opens a fully agentic AI assistant that does real work on the system, matching the macOS original exactly.
**Current focus:** Phase 02 — sprite-animation (next)

## Current Position

Phase: 01 (window-infrastructure) — **COMPLETE** ✓
Next: Phase 02 — sprite-animation

## Phase Progress

| Phase | Name | Plans | Status |
|-------|------|-------|--------|
| 01 | window-infrastructure | 2/2 | ✓ Complete |
| 02 | sprite-animation | 0/? | Pending |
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

**Key findings from Phase 1:**
- This machine has **no bottom panel** — only GNOME top menu bar (27px). Characters sit at `taskbar_top_y=1080` (screen bottom edge).
- DOCK hint caused **no strut reservation** — maximized windows fill full screen correctly.
- Claude binary: `/home/shanks/.npm-global/bin/claude` (found via login-shell PATH scan)
- Gemini binary: not installed

## Accumulated Context

### Decisions

- All phases: Python + GTK3 + pygame stack — all pre-installed on Ubuntu 22.04, zero new dependencies
- Phase 1: DOCK hint + keep_above + stick() + RGBA visual + CSS override — full sequence confirmed working
- Phase 1: Cairo OPERATOR_SOURCE clear mandatory — prevents frame bleed
- Phase 1: `taskbar_top_y = work.y + work.height` — bottom of workarea, works for both bottom-panel and no-panel systems
- Phase 2: Sprite sheet animation — HEVC transparent video unavailable on Linux; GdkPixbuf + Cairo DrawingArea
- Phase 3: Claude + Gemini for v1 — other providers deferred

### Pending Todos

- Plan Phase 2 (sprite animation — Bruce and Jazz walking)
- Phase 2: Check macOS assets for PNG sprite sheets vs HEVC video before planning
- Phase 3: PTY echo behavior — disable echo on slave fd with `termios`
- Phase 3: Validate Claude NDJSON `type` field names against installed binary
- Phase 6: Confirm AyatanaAppIndicator3 GIR typelib available (`apt install gir1.2-ayatanaappindicator3-0.1`)

### Blockers/Concerns

- None active — Phase 1 complete with all checks passing

## Session Continuity

Last session: 2026-04-14
Stopped at: Phase 1 complete — all WIN requirements satisfied, human checkpoint approved
Resume: run `/gsd:execute-phase 2` to plan and execute Phase 2
