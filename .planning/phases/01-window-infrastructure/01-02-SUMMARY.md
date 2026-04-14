---
plan: 01-02
phase: 01-window-infrastructure
status: complete
---

# Summary: Transparent Character Windows

## Files Created

| File | Key Exports |
|------|-------------|
| `lil_agents/character_window.py` | `CharacterWindow`, `CHARACTER_SIZES`, `VIDEO_ASPECT`, `HIT_TEST_ALPHA_THRESHOLD` |
| `lil_agents/app.py` | `LilAgentsApp`, `BRUCE_COLOR`, `JAZZ_COLOR` |
| `main.py` | Updated — full app launch when called without `--probe` |

## Human Checkpoint Result

**APPROVED** — all 7 checks passed:

1. **Position**: Bruce (green) at ~30% from left, Jazz (orange) at ~70%, both at bottom of screen
2. **Transparency**: Desktop wallpaper visible through transparent areas — no opaque boxes
3. **No taskbar entry**: Neither character appears in taskbar or Alt+Tab
4. **Always on top**: Rectangles stay above maximized windows
5. **Sticky**: Visible on all virtual desktops
6. **Click passthrough**: Opaque click prints `[Bruce] clicked at...`, transparent area passes through
7. **DOCK strut**: No strut reservation observed — maximized windows fill full screen correctly

## Observed Window Positions

- **Bruce**: x ≈ 551, y ≈ 850 (position_progress=0.3, size=large 200px)
- **Jazz**: x ≈ 1320, y ≈ 846 (position_progress=0.7, size=large 200px, y_offset=-7)

## Key Implementation Notes

- **DOCK hint**: No screen strut reservation observed on this machine with GNOME/Mutter
- **Transparency**: RGBA visual + `set_app_paintable(True)` + CSS `rgba(0,0,0,0)` override all required — confirmed working
- **Hit test**: Cairo ARGB32 byte 3 = alpha on little-endian; threshold=30 working correctly
- **Positioning**: `move()` called after `show_all()` as required by X11

## Requirements Satisfied

- WIN-01: Frameless, always-on-top, no taskbar/pager entry ✓
- WIN-02: Positioned above taskbar via `_NET_WORKAREA` ✓
- WIN-03: Sticky across all desktops ✓
- WIN-04: Per-pixel alpha click passthrough ✓
- WIN-05: Compositing check + degraded-mode warning code path ✓
