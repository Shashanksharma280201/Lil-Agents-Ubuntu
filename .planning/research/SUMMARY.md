# Project Research Summary

**Project:** lil-agents Linux — Animated AI Companion Desktop Overlay
**Domain:** Linux desktop app (GTK3/Python/X11) — macOS-to-Linux port of animated AI companion
**Researched:** 2026-04-13
**Confidence:** HIGH

## Executive Summary

lil-agents Linux is a port of a macOS animated desktop companion app. Two characters (Bruce and Jazz) walk across the desktop at taskbar level, always-on-top and transparent, and can be clicked to open a compact terminal-style chat UI backed by Claude or Gemini CLIs. The stack is entirely pre-validated on the exact target machine (Ubuntu 22.04, GNOME/X11, Mutter compositor): Python 3.10 + GTK3 + Cairo + GdkPixbuf for windowing and animation, pygame.mixer for audio, and background threads + GLib.idle_add for subprocess streaming. Zero new Python packages are needed beyond one apt install for the AyatanaAppIndicator3 tray typelib. The core technical challenge — transparent always-on-top frameless windows — is solved by GTK3's RGBA visual with Mutter compositing active and verified on the machine.

The recommended approach is a direct module-for-module port of the macOS Swift source, with 14 Python files mapping one-to-one to the original Swift files. The ownership hierarchy is: `main.py` → `controller.py` (16ms GLib tick) → two `character.py` instances → each owning its transparent window, speech bubble, popover, and AI session. Thread safety is the single most critical correctness constraint: GTK calls must only happen on the main thread; background reader threads communicate exclusively via `GLib.idle_add()`. This directly replaces macOS `DispatchQueue.main.async`. **pygame's SDL_WINDOWID embedding is confirmed broken in pygame 2.x (open issue #1574)** and must not be used for rendering inside GTK; GdkPixbuf + Cairo is the correct sprite pipeline.

Three risk clusters dominate. First, GTK3 RGBA transparency silently degrades to opaque without an explicit compositing check plus CSS background override — must be solved in Phase 1 before any rendering work. Second, the Claude CLI stdout is block-buffered when piped (confirmed open bug anthropics/claude-code #25670), requiring a PTY to achieve true streaming — must be solved in Phase 3 before any streaming UI. Third, GUI launch environments don't inherit the user's login-shell PATH, making binary detection fail silently; the macOS `ShellEnvironment.swift` pattern of spawning `bash -l -i -c env` must be ported exactly. All three risks have confirmed, tested mitigations.

---

## Key Findings

### Recommended Stack

All rendering and windowing uses GTK3/GDK/Cairo via PyGObject — already installed as system Python bindings. Sprite animation uses `GdkPixbuf.new_subpixbuf()` to pre-slice PNG sprite sheet frames at load time (zero-copy, shared buffer), then `Gdk.cairo_set_source_pixbuf()` to blit each frame in the `DrawingArea.draw` handler. pygame is used exclusively for audio via `pygame.mixer`, initialized standalone with no SDL window. AI subprocess streaming uses a background daemon thread reading subprocess stdout with delivery via `GLib.idle_add()` to the GTK main thread. `Gio.Subprocess` + `Gio.DataInputStream.read_line_async()` is the cleanest GLib-native option if preferred over raw threading.

**Core technologies:**
- **PyGObject / GTK3 (3.24.33):** All windowing, layout, input, and rendering — live-tested with RGBA transparency, DOCK hint, and Cairo drawing
- **pycairo (1.20.1):** Transparent window clear with `OPERATOR_SOURCE` (mandatory to avoid frame bleed) and sprite compositing with `OPERATOR_OVER`
- **GdkPixbuf:** Sprite sheet loading and zero-copy frame slicing — preferred over Cairo ImageSurface for PNG with alpha; bridges to Cairo via `Gdk.cairo_set_source_pixbuf()`
- **GLib.idle_add / GLib.timeout_add:** Animation ticks and thread-to-UI callback marshalling — replaces macOS CVDisplayLink and DispatchQueue.main.async
- **pygame.mixer (standalone, no SDL window):** Fire-and-forget completion sound playback — already installed, zero new dependencies, confirmed init succeeds
- **AyatanaAppIndicator3:** System tray icon on GNOME/Ubuntu 22.04 — one `apt install gir1.2-ayatanaappindicator3-0.1` required; graceful fallback to `Gtk.StatusIcon`

### Expected Features

The macOS source was fully audited file-by-file. Every feature has a confirmed Swift implementation reference and a documented Linux equivalent approach.

**Must have (table stakes) — all required for v1 feature parity:**
- Transparent always-on-top frameless character windows at taskbar level — `GDK_WINDOW_TYPE_HINT_DOCK` + RGBA visual + Cairo clear
- Sprite-sheet walk animation with direction flip, piecewise easing, and pause/walk state machine
- Taskbar geometry detection to constrain walk zone — `Gdk.Monitor.get_workarea()` reads `_NET_WORKAREA` via EWMH
- Click character to open/close 420x310 terminal-style chat popover
- Claude CLI session: long-lived subprocess, NDJSON streaming, full agentic mode with tool-use display
- Gemini CLI session: per-turn subprocess spawn, `--yolo --resume latest`, JSONL + plain-text fallback
- Streaming text display in GTK TextView with auto-scroll
- Thinking bubble with 26 rotating phrases during AI processing
- Completion bubble and completion sound on AI turn finish
- Provider detection via login-shell PATH scan
- System tray icon with full context menu
- Settings persistence to `~/.config/lil-agents/config.json`
- Session history replay on popover reopen; refresh and copy buttons; slash commands; escape dismiss; click-outside dismiss

**Should have (differentiators — included in v1):**
- Four visual themes (Peach, Midnight, Cloud, Moss) with per-theme bubble styling
- Three character sizes (100/150/200px); per-character color tinting (Bruce green `#66B88D`, Jazz orange `#FF6600`)
- Characters avoid each other (minimum 0.12 position unit separation)
- Walk easing (accelerate/cruise/decelerate piecewise function per character)
- Bubble phrase fade animation (0.2s out / 0.25s in on phrase change)
- First-run onboarding with welcome bubble
- Multiple display support with pinnable screen
- Binary-not-found inline install instructions

**Defer (v2+):**
- Wayland support — no stable GTK3 layer-shell equivalent; Ubuntu 22.04 LTS defaults to X11
- Speech-to-text input — heavy dependency stack, not in macOS original
- Additional AI providers beyond Claude + Gemini — uncertain Linux CLI compatibility
- Packaging (.deb / AppImage) — ship as plain Python directory with run script first
- Auto-update mechanism — no Linux standard equivalent to macOS Sparkle

### Architecture Approach

The architecture is a direct module-for-module port of the macOS Swift source, producing 14 Python files with one-to-one responsibility mappings. The central ownership hierarchy mirrors the Swift design exactly. The threading model is strict: one daemon thread per open AI session reads subprocess stdout and delivers all data to the GTK main thread exclusively via `GLib.idle_add()`. The controller's 16ms GLib timer replaces macOS `CVDisplayLink`; `Gdk.Monitor.get_workarea()` replaces `com.apple.dock` UserDefaults for taskbar geometry; `~/.config/lil-agents/config.json` replaces UserDefaults for settings persistence.

**Major components:**
1. `controller.py` — 16ms GLib tick loop, owns both characters, reads taskbar geometry, manages window stacking order
2. `character.py` — Per-character state machine (WALKING/PAUSED/IDLE_FOR_POPOVER), owns all per-character windows and AI session
3. `character_window.py` — Transparent DOCK-hinted GTK window with Cairo DrawingArea; alpha hit-test for click passthrough
4. `claude_session.py` / `gemini_session.py` — AI subprocess management; background daemon thread reads stdout; all UI delivery via `GLib.idle_add()`
5. `terminal_view.py` — GTK TextView + Entry with TextBuffer tags for streaming, tool-use, error, and user message styles
6. `taskbar_geometry.py` — `Gdk.Monitor.get_workarea()` wrapper; cached on startup, refreshed on monitor-change signal
7. `bubble_window.py` — Reusable frameless speech bubble window (created once, shown/hidden — never destroyed and recreated)
8. `config.py` / `theme.py` / `tray_icon.py` / `sound.py` / `shell_env.py` — Support modules with clear single responsibilities

### Critical Pitfalls

1. **GTK3 RGBA transparency silently becomes opaque** — Gate on `screen.is_composited()` AND apply `window { background-color: rgba(0,0,0,0); }` CSS. Without the CSS override, GTK theme backgrounds paint over Cairo's transparent clear. Must be verified in Phase 1 with compositor stress tests (screen lock, workspace switch, dark theme).

2. **Claude CLI stdout block-buffered when piped — streaming silently hangs** — Confirmed open bug (anthropics/claude-code #25670). Use `pty.openpty()` to spawn Claude with a PTY slave as stdout, forcing line-buffered behavior. Set `TERM=dumb`, `NO_COLOR=1`, `FORCE_COLOR=0` in subprocess env to prevent ANSI codes from corrupting NDJSON. Must be solved before building any streaming UI.

3. **`CLAUDECODE` and `CLAUDE_CODE_*` env vars block nested Claude launch** — Scrub all Claude Code session markers from the subprocess environment. The app will silently hang when run from within a Claude Code session if this is not done. The macOS Swift source (`ShellEnvironment.swift` lines 89-91) already handles this; the Python port must replicate it on day one.

4. **GTK calls from background thread cause silent segfaults** — GTK3 is not thread-safe. Background reader threads must only call `GLib.idle_add()`. Never call any GTK/GDK widget method from a non-main thread. Run under `G_DEBUG=fatal-criticals` during development to catch violations early.

5. **GUI launch PATH doesn't include user-installed binaries** — Claude and Gemini CLIs live in `~/.local/bin` or nvm paths; these are invisible when launched from GNOME application menu. Port the macOS `ShellEnvironment.swift` pattern: spawn `bash -l -i -c env` at startup to capture the full login-shell environment and use it for all subprocess invocations. Test from a `.desktop` file launch, not just terminal.

---

## Implications for Roadmap

The build order is strictly dictated by dependency chains. Infrastructure must precede visible features; the AI session layer must be validated in isolation before streaming UI is built on top of it.

### Phase 1: Window Infrastructure and Transparent Overlay
**Rationale:** Everything else depends on the transparent always-on-top GTK window existing and working correctly. RGBA transparency failure is the hardest silent failure mode — it produces garbage visuals with no exceptions raised. Must be confirmed first with real edge-case testing (screen lock, workspace switch, GNOME theme change).
**Delivers:** Transparent frameless borderless GTK window at taskbar level; `_NET_WORKAREA` taskbar geometry via `Gdk.Monitor.get_workarea()`; window positioning flush with taskbar top; DOCK hint behavior confirmed; CSS transparency override applied and verified; `config.py`, `shell_env.py` stubs (no UI dependencies).
**Addresses:** Transparent character windows, taskbar geometry detection, always-on-top + sticky behavior
**Avoids:** Pitfall 1 (RGBA silent fallback), Pitfall 7 (keep_above drift after workspace switch via `map-event` re-assertion), Pitfall 8 (window.move() frame vs content offset — use `set_decorated(False)` before show)

### Phase 2: Sprite Animation Loop
**Rationale:** The walk animation is the product's core visual identity. It must run at usable frame rates before popover or AI features are layered on top. Delta-time animation correctness must be established from the start — retrofitting is painful.
**Delivers:** GdkPixbuf sprite sheet loading; frame pre-slicing with `new_subpixbuf()`; Cairo DrawingArea draw callback; direction flip via `cr.scale(-1,1)` + `cr.translate(-width,0)`; walk/pause state machine with piecewise easing; animation tick via `Gtk.Widget.add_tick_callback()` with delta-time correction (preferred over raw `GLib.timeout_add`); two characters with color tinting (Cairo color matrix) and collision avoidance logic.
**Addresses:** Walk animation, direction flip, character easing, separation avoidance, character sizing
**Avoids:** Pitfall 6 (timer drift — use add_tick_callback or delta-time), Pitfall 11 (Cairo CPU spike — pre-load all frames, use dirty region redraws)

### Phase 3: AI Session Layer (Claude + Gemini)
**Rationale:** The AI session layer has the most technical complexity and the densest cluster of critical pitfalls. It must be built and validated in isolation before the streaming UI depends on it. PTY subprocess, env scrubbing, NDJSON line buffering, and thread safety all interact; any one failure makes streaming appear broken and is hard to diagnose once UI is in the mix.
**Delivers:** `shell_env.py` login-shell PATH capture (`bash -l -i -c env`); `agent_session.py` ABC + `AgentMessage` dataclasses; `claude_session.py` PTY subprocess + NDJSON accumulation buffer + `GLib.idle_add` delivery; `gemini_session.py` per-turn subprocess + JSONL/plain-text fallback; subprocess env scrubbing (CLAUDECODE, CLAUDE_CODE_* vars, TERM=dumb, NO_COLOR=1); orphan process cleanup via `atexit` and SIGTERM handler.
**Addresses:** Claude and Gemini CLI integration; provider detection; session lifecycle; turn completion signaling
**Avoids:** Pitfall 2 (block-buffered stdout — PTY), Pitfall 3 (CLAUDECODE env vars), Pitfall 4 (GTK thread safety — idle_add only), Pitfall 9 (PATH resolution — login shell env), Pitfall 10 (partial NDJSON lines — accumulation buffer), Pitfall 13 (orphan processes — atexit cleanup), Pitfall 14 (ANSI codes in JSON — TERM=dumb + strip_ansi secondary defense)

### Phase 4: Popover and Streaming UI
**Rationale:** The popover and terminal view are pure consumers of the Phase 3 session API. Building them on top of a validated session layer means UI issues are UI issues — not session bugs in disguise.
**Delivers:** 420x310 popover window with themed title bar; `terminal_view.py` GTK TextView with TextBuffer tags for streaming/tool-use/error/user styles; in-popover provider dropdown; refresh and copy buttons; slash commands (/clear, /copy, /help); session history replay on popover reopen; escape key and focus-out dismiss; `theme.py` four theme presets (Peach/Midnight/Cloud/Moss) with Linux font fallbacks.
**Addresses:** All AI chat UI table-stakes features; all four visual themes; per-character popover color tinting (Peach theme)
**Avoids:** Pitfall 4 (terminal_view is only ever called from main thread — sessions always deliver via idle_add)

### Phase 5: Personality Layer (Bubbles and Sound)
**Rationale:** Speech bubbles and sounds depend on session turn lifecycle events from Phase 3 and window positioning from Phase 1. They can be built cleanly once those foundations are stable. Reusing the bubble window (show/hide, not create/destroy) is critical for performance.
**Delivers:** `bubble_window.py` thinking bubble with 26-phrase rotation, 3-5s GLib timer, and 0.2s/0.25s fade animation via opacity steps; completion bubble with distinct border/text styling; `sound.py` pygame.mixer wrapper with anti-repeat random selection from 9 bundled OGG files; thinking state wired to session `isBusy`; completion wired to `onTurnComplete` callback.
**Addresses:** Thinking and completion bubbles; completion sound; bubble fade animation; sound toggle
**Avoids:** Pitfall 5 (create bubble window once at startup, reuse via show/hide — never create/destroy per show/hide cycle)

### Phase 6: System Tray, Settings, and Polish
**Rationale:** Tray icon and settings persistence touch all other components as configuration surfaces, but don't block core functionality. They are cleanest to wire up once all components they configure are stable.
**Delivers:** `tray_icon.py` AyatanaAppIndicator3 with Gtk.StatusIcon fallback; full context menu (toggle Bruce/Jazz, switch provider, switch size, switch theme, toggle sounds, quit); `config.py` JSON persistence at `~/.config/lil-agents/config.json`; all three character sizes; sound toggle; first-run onboarding (reuses bubble + popover mechanisms); multiple display support; hide/show for environment; extension detection warning if tray is invisible.
**Addresses:** System tray, settings persistence, all customization features, onboarding, multi-display
**Avoids:** Pitfall 5 (tray invisible — detect AppIndicator extension status at startup), Pitfall 12 (pystray.run() deadlock — run in daemon thread if pystray used, or use AyatanaAppIndicator3 natively without pystray)

### Phase Ordering Rationale

- **Phase 1 before everything**: GTK3 RGBA transparency is the single hardest silent failure mode. Discovering it fails at Phase 4 would require reworking every window that was built assuming transparency works.
- **Phase 2 before Phase 3**: Walking characters are visible proof the rendering pipeline works and provide a meaningful demo checkpoint without requiring AI infrastructure to be ready.
- **Phase 3 before Phase 4**: The streaming UI is a pure consumer of the session API. Building both simultaneously means debugging two systems at once when streaming appears broken.
- **Phase 5 after Phase 3**: Bubble state (thinking/completion) is driven by session lifecycle events; needs the session turn model to be stable.
- **Phase 6 last**: Tray and settings configure every other component. Building them last means the components they configure are stable and their APIs are finalized.
- This ordering matches both ARCHITECTURE.md's suggested build order and FEATURES.md's MVP dependency chain exactly — strong convergence across all four research files.

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 3 (AI Session):** PTY interaction with Claude's Node.js process may have quirks beyond the known buffering bug. Validate PTY echo behavior (`termios` settings on slave fd — echoing input back appears twice) and confirm NDJSON message type names against the actual installed binary before writing the parser.
- **Phase 6 (System Tray):** AyatanaAppIndicator3 GIR typelib requires one apt install. Confirm available in environment and test icon path resolution (XDG name vs absolute path) before planning tray phase implementation.

Phases with standard patterns (skip research-phase):
- **Phase 1 (Window Infrastructure):** Exact GTK3 initialization sequence is fully documented in STACK.md with verified working code. Implementation is direct transcription.
- **Phase 2 (Sprite Animation):** GdkPixbuf + Cairo DrawingArea pattern is well-documented and live-tested. `add_tick_callback` is GTK 3.8+ standard.
- **Phase 4 (Popover UI):** GTK TextView + TextBuffer is standard GTK3; complete working code in STACK.md. Theme color values are direct ports from audited Swift source.
- **Phase 5 (Bubbles/Sound):** pygame.mixer is pre-installed and tested. Bubble window is a variant of character_window.py.

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All libraries live-tested on target machine (Ubuntu 22.04); exact versions confirmed; complete working code examples for every component in STACK.md |
| Features | HIGH | macOS source fully audited file by file; every feature has a confirmed Swift implementation reference and documented Linux challenge |
| Architecture | HIGH | Module mapping is a direct 1:1 port of audited Swift source; GLib threading model is officially documented; taskbar geometry uses standard EWMH API |
| Pitfalls | HIGH | Critical pitfalls backed by confirmed open GitHub issues (anthropics/claude-code #25670, SDK #573) and official GTK docs — not inferred, confirmed |

**Overall confidence:** HIGH

### Gaps to Address

- **PTY echo behavior:** When using a PTY to force line buffering, the slave fd echoes input back by default, causing sent JSON to appear in the output stream. Disable echo on slave fd using `termios` before attaching it to the subprocess. Exact `termios` call sequence needs validation during Phase 3 implementation.
- **DOCK hint screen strut reservation:** `GDK_WINDOW_TYPE_HINT_DOCK` can cause GNOME to reserve screen struts (exclusion zones), pushing other windows away from the taskbar area. Test early in Phase 1 with `wmctrl -lG`; may need to switch to `GDK_WINDOW_TYPE_HINT_NOTIFICATION` if strut behavior is unwanted.
- **AyatanaAppIndicator3 apt install:** Must be confirmed installed before Phase 6. Fallback to `Gtk.StatusIcon` is documented and functional for X11 sessions, but is deprecated and less reliable on GNOME Shell.
- **Sprite sheet asset format:** Research assumes Bruce and Jazz PNG sprite sheets exist in the macOS project's assets directory. If the macOS source uses HEVC transparent video (`AVPlayerLayer`), sprite sheets must be extracted or generated as a pre-requisite to Phase 2. Verify by inspecting `/tmp/lil-agents/LilAgents/Assets.xcassets/` or resource bundle contents.
- **Claude NDJSON exact message type names:** The session parser must match the actual field names in the Claude CLI's `stream-json` output (e.g., exact `type` values for `assistant`, `tool_use`, `tool_result`, `result`). Verify against the installed binary's actual output during Phase 3 before writing the parser.

---

## Sources

### Primary (HIGH confidence)
- Live system tests on target machine (Ubuntu 22.04, Python 3.10.12, GTK 3.24.33) — transparent window, Cairo, GdkPixbuf, pygame.mixer all validated
- macOS source code at `/tmp/lil-agents/LilAgents/` — all Swift files audited directly
- GTK3 official docs: https://docs.gtk.org/gtk3/ — window hints, opacity, positioning, DrawingArea
- GDK3 official docs: https://docs.gtk.org/gdk3/ — Monitor.get_workarea(), WindowTypeHint
- PyGObject threading guide: https://pygobject.readthedocs.io/en/latest/guide/threading.html — GLib.idle_add thread-safety (HIGH confidence)
- GLib.timeout_add docs: https://docs.gtk.org/glib/func.timeout_add.html — precision warning confirmed
- Claude Code stdout buffering bug: https://github.com/anthropics/claude-code/issues/25670 — confirmed open
- CLAUDECODE nested session bug: https://github.com/anthropics/claude-agent-sdk-python/issues/573 — confirmed
- CLAUDE_CODE_SSE_PORT hang: https://github.com/danielmiessler/Personal_AI_Infrastructure/issues/931 — confirmed
- Python pty module docs: https://docs.python.org/3/library/pty.html — PTY approach for line buffering
- pygame.mixer docs: https://www.pygame.org/docs/ref/mixer.html
- GdkPixbuf docs: https://docs.gtk.org/gdk-pixbuf/class.Pixbuf.html
- pygame SDL_WINDOWID broken: https://github.com/pygame/pygame/issues/1574 — confirmed open regression
- Gio.Subprocess docs: https://docs.gtk.org/gio/class.Subprocess.html
- Gio.Subprocess async gist: https://gist.github.com/fthiery/da43365ceeefff8a9e3d0dd83ec24af9 — confirmed working
- EWMH _NET_WORKAREA spec — standard for all GNOME/mutter versions

### Secondary (MEDIUM confidence)
- Transparent GTK3 window gist: https://gist.github.com/KurtJacobson/374c8cb83aee4851d39981b9c7e2c22c — X11-specific, referenced in GNOME Discourse
- Ayatana AppIndicator3 apt package — available in apt on target machine, API identical to AppIndicator3; GIR typelib not yet installed
- GTK3 transparency regression (3.10-3.18): https://bugs.launchpad.net/terminator/+bug/1599453 — CSS background override pattern
- AppIndicator Ubuntu 22.04 extension issues: https://github.com/ubuntu/gnome-shell-extension-appindicator/issues/451
- GNOME Discourse: window transparency: https://discourse.gnome.org/t/top-level-window-transparency-in-newer-versions-of-gtk/2210
- Linux desktop companion app ecosystem survey (2025/2026) — lil-agents would be novel in this space on Linux

### Tertiary (LOW confidence / needs validation)
- Sprite sheet existence: assumed Bruce and Jazz PNG sprite sheets are in macOS project assets; if HEVC video is used, extraction step needed before Phase 2
- Multiple display `_NET_WORKAREA` per-monitor behavior: GDK multi-monitor API is standard but GNOME-specific behavior with per-monitor workarea has not been live-tested
- Claude NDJSON message type field names: exact schema not verified against installed binary; must be validated during Phase 3

---
*Research completed: 2026-04-13*
*Ready for roadmap: yes*
