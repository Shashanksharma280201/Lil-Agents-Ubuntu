---
plan: 01-01
phase: 01-window-infrastructure
status: complete
---

# Summary: Project Scaffold + Foundation Modules

## Files Created

| File | Key Exports |
|------|-------------|
| `lil_agents/__init__.py` | Package marker |
| `lil_agents/config.py` | `AppConfig`, `load()`, `save()`, `CONFIG_PATH` |
| `lil_agents/shell_env.py` | `resolve_shell_env()`, `find_binary()`, `build_clean_env()` |
| `lil_agents/taskbar_geometry.py` | `TaskbarGeometry`, `get_taskbar_geometry()`, `is_compositing_active()`, `should_show_characters()` |
| `main.py` | Entry point with `--probe` flag |

## Observed Values (this machine)

- **Compositing**: active (`is_compositing_active()` = True)
- **Screen geometry**: 1920x1080, origin (0,0)
- **Workarea**: 1920x1053, origin (0,27) — 27px top menu bar
- **taskbar_top_y**: 1080 (characters sit at screen bottom — no bottom panel)
- **taskbar_height**: 0 (no bottom panel; GNOME top bar only)
- **Claude binary**: `/home/shanks/.npm-global/bin/claude` (found via login-shell PATH)
- **Gemini binary**: `null` (not installed)

## Deviations from Plan

- `taskbar_height=0` because this machine has only a top GNOME menu bar (27px), not a bottom panel. Updated `get_taskbar_geometry()` to detect bottom vs top panels separately. Characters correctly position at `taskbar_top_y=1080` (screen bottom).
- Python 3.10 does not support `list[str] | None` type hints — changed to `list = None` for compatibility.

## Verification Results

- Config round-trip: OK
- shell_env PATH dirs: 31 (login-shell env captured successfully)
- `build_clean_env()` strips all CLAUDE_CODE_* vars, sets TERM=dumb, NO_COLOR=1: OK
- `python3 main.py --probe` exits 0 with valid JSON: OK
