# Domain Pitfalls

**Domain:** Linux desktop AI companion app — GTK3/Python/X11, animated sprites, subprocess streaming
**Researched:** 2026-04-13
**Overall confidence:** HIGH (verified with official docs and confirmed open bug reports)

---

## Critical Pitfalls

Mistakes that cause rewrites, crashes, or permanently broken features.

---

### Pitfall 1: GTK3 Transparency Silently Falls Back to Opaque Without Compositor Check

**What goes wrong:** You call `window.set_visual(screen.get_rgba_visual())` and assume transparency works. On some GNOME configurations — remote desktop, VM, locked compositor, or certain GNOME themes — `get_rgba_visual()` returns `None` or `screen.is_composited()` returns `False`. Drawing with alpha then produces an opaque black or grey rectangle. No exception is raised; it just looks wrong.

**Why it happens:** X11 RGBA transparency requires an active compositing manager (Mutter, in GNOME's case). If compositing is off or the RGBA visual is unavailable, GTK silently continues with the default visual, which has no alpha channel. Additionally, GTK themes can inject opaque CSS backgrounds (`background-color: #rrggbb`) that override your RGBA drawing even when the visual is correct.

**Root cause in GTK3:** Known regression introduced between GTK 3.10 and 3.18: window backgrounds defaulted to an opaque color, breaking RGBA. Must explicitly apply CSS `background-color: rgba(0,0,0,0)` on the window itself.

**Consequences:** Characters appear on solid black/grey boxes. Entire visual premise of the app is destroyed.

**Prevention:**
```python
screen = window.get_screen()
visual = screen.get_rgba_visual()
if visual is not None and screen.is_composited():
    window.set_visual(visual)
window.set_app_paintable(True)
# Critical: force transparent window background via CSS
css = b"window { background-color: rgba(0,0,0,0); }"
provider = Gtk.CssProvider()
provider.load_from_data(css)
Gtk.StyleContext.add_provider_for_screen(
    screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
)
```

**Detection:** Test with `gsettings set org.gnome.desktop.wm.preferences theme 'Adwaita-dark'` and with compositor disabled via `LIBGL_ALWAYS_SOFTWARE=1`. Any opaque artifact = this bug.

**Graceful degradation:** If `screen.is_composited()` returns False at runtime, fall back to a solid-background mode rather than crashing or drawing garbage. Show a user-facing notice.

**Phase:** Phase 1 (Window scaffolding) — must be solved before any rendering work proceeds.

---

### Pitfall 2: Claude CLI Stdout Is Block-Buffered When Piped — Streaming Silently Hangs

**What goes wrong:** You spawn `claude -p --output-format stream-json --input-format stream-json` with `stdout=subprocess.PIPE`. The process starts, you send a JSON message, and nothing comes back until either the pipe buffer fills (~4-8 KB) or the process exits. The UI appears frozen and the "thinking" state never resolves.

**Why it happens:** Confirmed open bug in anthropics/claude-code (issue #25670). When stdout is a pipe (not a TTY), the Node.js process defaults to block-buffering. NDJSON lines accumulate in the 4096-byte kernel pipe buffer. Claude may respond with small JSON chunks that don't trigger a flush.

**Consequence:** The app appears to hang on every query. Users see the thinking indicator indefinitely.

**Prevention — PTY approach (recommended):**
```python
import pty, os

master_fd, slave_fd = pty.openpty()
proc = subprocess.Popen(
    [claude_binary, '-p', '--output-format', 'stream-json',
     '--input-format', 'stream-json', '--verbose',
     '--dangerously-skip-permissions'],
    stdin=subprocess.PIPE,
    stdout=slave_fd,
    stderr=slave_fd,
    close_fds=True
)
os.close(slave_fd)
# Read from master_fd in a background thread
```

A PTY makes the child process believe it is talking to a terminal, restoring line-buffered behavior.

**Prevention — stdbuf alternative:**
```python
proc = subprocess.Popen(
    ['stdbuf', '-oL', claude_binary, '-p', ...],
    stdout=subprocess.PIPE, ...
)
```

`stdbuf` is available on Ubuntu 22.04 (`coreutils` package) and works via `LD_PRELOAD`. Less reliable than PTY for Node.js processes that manage their own buffering.

**Warning signs:** Process starts (no exception), but `readline()` or `read()` blocks indefinitely on the first message.

**Phase:** Phase 3 (Claude session integration) — must be solved before any streaming UI work.

---

### Pitfall 3: CLAUDECODE and CLAUDE_CODE_* Environment Variables Block Nested Claude Launch

**What goes wrong:** The app is tested interactively in a terminal where Claude Code is already running (e.g., the developer used `claude` to write this code). The child process inherits `CLAUDECODE=1` and `CLAUDE_CODE_SSE_PORT` from the parent environment. Claude CLI detects these and either refuses to start ("nested session not allowed") or starts but silently hangs during initialization due to `CLAUDE_CODE_SSE_PORT` pointing to an active parent session.

**Why it happens:** This is a confirmed multi-issue bug across the Claude Code SDK (anthropics/claude-agent-sdk-python #573, anthropics/claude-code #28839). The macOS Swift reference implementation already handles this correctly — see `ShellEnvironment.swift` lines 89-91 which explicitly remove both variables. The Python port must replicate this.

**Consequences:** App launches fine in normal use but is completely broken when the developer runs it. Silent hang with no error output is the most insidious form.

**Prevention:** Before spawning Claude or Gemini subprocess, scrub the inherited environment:
```python
import os

def build_clean_env():
    env = os.environ.copy()
    # Remove Claude Code session markers
    for key in ['CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT', 'CLAUDE_CODE_SSE_PORT',
                 'CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_CODE_SESSION_ID']:
        env.pop(key, None)
    # Ensure TERM doesn't confuse output detection
    env['TERM'] = 'dumb'
    return env
```

**Detection warning sign:** App works when launched from a fresh terminal but hangs when launched from within a Claude Code session or from another app that inherited its environment.

**Phase:** Phase 3 (Claude session integration) — day-one requirement.

---

### Pitfall 4: GTK Main Loop + Background Thread — Direct Widget Calls From Thread Crash Silently

**What goes wrong:** A background thread reading subprocess stdout calls a GTK widget method directly (e.g., `text_buffer.insert_at_cursor(line)` or `window.queue_draw()`). GTK3 is not thread-safe. This causes race conditions that manifest as intermittent crashes, corrupted display state, or a hard segfault — not a Python exception — with no traceback.

**Why it happens:** GTK+ and GDK must only be called from the thread that ran `Gtk.main()` (the main thread). Background threads can safely call GLib functions only.

**Consequences:** Non-deterministic crashes. Extremely hard to debug because symptoms vary (sometimes works, sometimes SIGSEGV).

**Prevention:** Use `GLib.idle_add()` to marshal any GTK calls back to the main thread:
```python
import threading
from queue import Queue, Empty
from gi.repository import GLib

output_queue = Queue()

def reader_thread(proc):
    """Runs in background thread — NEVER touches GTK here."""
    for line in iter(proc.stdout.readline, b''):
        output_queue.put(line.decode('utf-8', errors='replace'))

def poll_output():
    """Called by GLib main loop — safe to touch GTK here."""
    try:
        while True:
            line = output_queue.get_nowait()
            # Safe: we are in the GTK main thread
            update_chat_widget(line)
    except Empty:
        pass
    return True  # keep scheduling

GLib.timeout_add(16, poll_output)
threading.Thread(target=reader_thread, args=(proc,), daemon=True).start()
```

**Critical rule:** `output_queue.put()` is the only thing the background thread does. All GTK calls live in `poll_output()`.

**Detection:** Run under `G_DEBUG=fatal-criticals python app.py` — GTK warnings become fatal, surfacing thread violations earlier.

**Phase:** Phase 3 (Claude session integration) and Phase 2 (animation loop) — threading architecture must be established before either feature.

---

### Pitfall 5: System Tray Invisible on Stock Ubuntu 22.04 GNOME Without Extension

**What goes wrong:** You implement the tray icon with `AppIndicator3` or `pystray`. On a fresh Ubuntu 22.04 install that has never had the AppIndicator extension configured, the icon silently does not appear. No error. The menu is unreachable.

**Why it happens:** GNOME Shell removed system tray support at version 3.26. The required extension "AppIndicator and KStatusNotifierItem Support" (extensions.gnome.org/extension/615) must be installed and enabled. Ubuntu 22.04 ships with a version of this extension pre-installed but it can be disabled by users. The "Ubuntu AppIndicators" listing on extensions.gnome.org is a decoy — it does nothing.

**Additional dependency issue:** `gir1.2-appindicator3-0.1` may not be installed. Ubuntu 22.04 also ships `gir1.2-ayatanaappindicator3-0.1` as a replacement; code must try both.

**Consequences:** Primary control surface (hide/show characters, switch provider, mute sounds) is inaccessible. Users see no feedback that the app is running.

**Prevention:**
1. Import with fallback:
```python
try:
    import gi
    gi.require_version('AppIndicator3', '0.1')
    from gi.repository import AppIndicator3
    INDICATOR_BACKEND = 'appindicator3'
except (ValueError, ImportError):
    try:
        gi.require_version('AyatanaAppIndicator3', '0.1')
        from gi.repository import AyatanaAppIndicator3 as AppIndicator3
        INDICATOR_BACKEND = 'ayatana'
    except (ValueError, ImportError):
        INDICATOR_BACKEND = None
```

2. On startup, detect if the extension is active:
```python
import subprocess
result = subprocess.run(
    ['gnome-extensions', 'info', 'ubuntu-appindicators@ubuntu.com'],
    capture_output=True, text=True
)
if 'ENABLED' not in result.stdout:
    # Show in-app notification about missing tray support
```

3. If both fail: log a warning and make the app still fully functional without tray (keyboard shortcut or character click is the only entry point).

**pystray threading note:** On Linux with a GTK toolkit, run `icon.run()` in a daemon thread, NOT in the main thread (which is occupied by `Gtk.main()`). Use `pystray.Icon.run_detached()` as the cleanest approach.

**Phase:** Phase 4 (system tray) — but detection/fallback logic is Phase 1 (startup checks).

---

## Moderate Pitfalls

### Pitfall 6: GLib.timeout_add Does Not Guarantee 60fps — Timer Drift Causes Choppy Animation

**What goes wrong:** You call `GLib.timeout_add(16, animate_frame)`. Characters appear to stutter or animate at inconsistent speeds. On a loaded system, callbacks fire at 20-40ms intervals instead of 16ms, causing visible jitter.

**Why it happens:** `GLib.timeout_add` explicitly states in official docs: "Since the timeout is given in whole number of milliseconds, the precision of the timeout is limited by the resolution of the system clock. It also runs "as soon as possible after the given interval", so it is not suitable for precise timing." When the main loop is processing other events (GTK redraws, subprocess I/O callbacks), the timer fires late.

**Prevention — delta-time correction:**
```python
from gi.repository import GLib
import time

last_frame_time = time.monotonic()

def animate_frame():
    global last_frame_time
    now = time.monotonic()
    dt = now - last_frame_time  # actual elapsed time
    last_frame_time = now
    # Update animation state using dt, not assuming fixed 16ms
    update_sprite_position(dt)
    drawing_area.queue_draw()
    return True

GLib.timeout_add(16, animate_frame)
```

**Better alternative — `Gtk.Widget.add_tick_callback()`:** Available in GTK 3.8+, this syncs to the display's frame clock via `GdkFrameClock`. It is the GTK equivalent of macOS `CVDisplayLink` used in the reference implementation.
```python
def tick_callback(widget, frame_clock, user_data):
    timestamp_us = frame_clock.get_frame_time()  # microseconds
    widget.queue_draw()
    return True  # GLib.SOURCE_CONTINUE

drawing_area.add_tick_callback(tick_callback, None)
```

**Warning sign:** Characters move at different speeds when the system is under load or when the chat window is open and processing.

**Phase:** Phase 2 (animation loop) — must use delta-time from day one; retrofitting is painful.

---

### Pitfall 7: always-on-top Windows Appear Behind GNOME Taskbar After Workspace Switch or Screen Lock

**What goes wrong:** Characters sit correctly above the taskbar at launch. After switching workspaces, locking and unlocking the screen, or opening a fullscreen window and returning, the characters drop behind the taskbar or disappear entirely. `set_keep_above(True)` was only called once at window creation.

**Why it happens:** GNOME's Mutter window manager can reassign window stacking order on certain events. `set_keep_above()` is a WM hint, not an enforced constraint — the WM may re-evaluate stacking. The `GDK_WINDOW_TYPE_HINT_DOCK` hint helps but is not sufficient alone.

**Prevention:** Combine all relevant EWMH hints AND re-assert after focus/map events:
```python
def setup_window_hints(win):
    win.set_type_hint(Gdk.WindowTypeHint.DOCK)
    win.set_keep_above(True)
    win.set_decorated(False)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.stick()  # Show on all workspaces

def on_map_event(win, event):
    # Re-assert keep_above after window is mapped/remapped
    win.set_keep_above(True)

window.connect('map-event', on_map_event)
```

**Also:** `GDK_WINDOW_TYPE_HINT_DOCK` causes some WMs to reserve screen struts (exclusion zones). This can push other windows away from the taskbar area. Test whether the dock hint is actually needed or whether `NOTIFICATION` hint + `keep_above` is sufficient.

**Phase:** Phase 1 (window scaffolding) — must be verified with real screen lock/workspace switch testing, not just visual inspection at launch.

---

### Pitfall 8: Window Position Drift — `window.move()` Positions Relative to WM Frame Not Content

**What goes wrong:** You call `window.move(x, taskbar_y - height)` to position the character at the exact top edge of the GNOME taskbar. The character appears several pixels higher or lower than expected. The offset varies by GNOME theme and scale factor.

**Why it happens:** By default, `Gtk.Window.move()` positions the window manager frame (the outer decoration border). For a decorated window, the content area starts offset from this position. For an undecorated window (`set_decorated(False)`), the frame and content area are the same, but the WM may still apply a 1-pixel adjustment.

**Prevention:** Always call `set_decorated(False)` before showing the window. Verify actual rendered position with:
```python
gdk_win = window.get_window()
if gdk_win:
    origin_x, origin_y = gdk_win.get_origin()  # actual screen coords
```

Use `get_origin()` for ground truth, not `get_position()`.

**Phase:** Phase 1 (window scaffolding) — determines whether characters sit flush with the taskbar.

---

### Pitfall 9: PATH Resolution Fails for claude/gemini Binaries in GUI Launch

**What goes wrong:** `subprocess.Popen(['claude', ...])` raises `FileNotFoundError`. The developer runs the app from a terminal where `which claude` returns `/home/user/.local/bin/claude`, but when launched via `.desktop` file, GNOME launcher, or autostart, `claude` is not on the inherited PATH.

**Why it happens:** GUI app launches do not source `~/.bashrc`, `~/.zshrc`, or login shell profiles. The process inherits only the systemd user environment, which has a minimal PATH: `/usr/local/bin:/usr/bin:/bin`. Tools installed via `npm install -g` (Claude CLI), `pip install --user`, or any version manager (nvm, pyenv) are invisible.

**The macOS reference approach** (`ShellEnvironment.swift`) spawns `zsh -l -i -c env` to capture the full login shell environment. The Python equivalent:
```python
import subprocess, os

def resolve_shell_env():
    """Capture login shell PATH — run once at startup and cache."""
    try:
        result = subprocess.run(
            ['/bin/bash', '-l', '-i', '-c',
             'echo ---ENV_START--- && env && echo ---ENV_END---'],
            capture_output=True, text=True, timeout=5
        )
        output = result.stdout
        start = output.find('---ENV_START---\n')
        end = output.find('\n---ENV_END---')
        if start != -1 and end != -1:
            env_block = output[start + len('---ENV_START---\n'):end]
            env = {}
            for line in env_block.splitlines():
                if '=' in line:
                    k, _, v = line.partition('=')
                    env[k] = v
            return env
    except Exception:
        pass
    return None

def find_binary(name):
    shell_env = resolve_shell_env()
    search_path = shell_env.get('PATH', '') if shell_env else ''
    fallbacks = [
        os.path.expanduser(f'~/.local/bin/{name}'),
        os.path.expanduser(f'~/.local/share/{name}/bin/{name}'),
        f'/usr/local/bin/{name}',
        f'/usr/bin/{name}',
    ]
    for dir_ in search_path.split(':'):
        candidate = os.path.join(dir_, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    for path in fallbacks:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None
```

**Warning sign:** App works from terminal (`./app.py`) but "Claude CLI not found" when launched from application menu.

**Phase:** Phase 3 (Claude session) — test from a `.desktop` file launch, not just terminal, before shipping.

---

### Pitfall 10: NDJSON Line Buffer Splits Across Multiple Reads — Partial JSON Silently Discarded

**What goes wrong:** The output reader receives data from stdout in arbitrary chunks. A single JSON line arrives as two separate read events: `{"type": "assis` then `tant","message":...}\n`. The first chunk fails JSON parsing and is discarded. Responses are silently lost or incomplete.

**Why it happens:** Python `subprocess.PIPE` reads deliver whatever bytes are available in the kernel buffer — not complete lines. This is fundamental to how pipes work on Linux.

**Prevention:** Maintain an explicit line accumulation buffer (same pattern as the Swift `lineBuffer` in `ClaudeSession.swift`):
```python
line_buffer = ""

def process_output_chunk(data: str):
    global line_buffer
    line_buffer += data
    while '\n' in line_buffer:
        line, _, line_buffer = line_buffer.partition('\n')
        line = line.strip()
        if line:
            parse_ndjson_line(line)
```

Use `readline()` rather than `read()` when possible, but `readline()` on a non-blocking fd can still return partial lines under PTY. The accumulation buffer is the safe approach regardless.

**Phase:** Phase 3 (Claude session) — cannot be skipped; without this, streaming is unreliable.

---

## Minor Pitfalls

### Pitfall 11: Cairo Sprite Rendering Performance — Full Redraw Every Frame Is Expensive

**What goes wrong:** Each `DrawingArea::draw` signal handler clears the entire widget and redraws the sprite from scratch using Cairo `surface_from_pixbuf()`. CPU usage spikes to 15-30% even for a simple 128x128 sprite animation on a modern machine.

**Why it happens:** Cairo is a vector/software renderer with no GPU acceleration. Full surface blits of pre-loaded PNG data are faster than vector ops, but still expensive at 60fps.

**Prevention:**
- Pre-load all sprite frames as `cairo.ImageSurface` at startup. Do NOT load from disk each frame.
- Call `widget.queue_draw_area(x, y, w, h)` (dirty region) instead of `queue_draw()` (full widget).
- If using pygame for sprite rendering (the planned approach), render into a pygame surface and blit to Cairo via shared memory buffer — verify this integration path works under PyGObject before committing to it.
- Confirm `SDL_WINDOWID` XID trick is still functional with PyGObject introspection; it was broken in some versions.

**Phase:** Phase 2 (animation loop).

---

### Pitfall 12: pystray `run()` Blocks — Deadlocks GTK Main Loop If Called Wrong

**What goes wrong:** `pystray.Icon.run()` is called on the main thread before `Gtk.main()`. GTK never starts. OR: `pystray.Icon.run()` is called in a thread that tries to update GTK widgets, causing a thread-safety violation.

**Prevention:** On Linux, `pystray.Icon.run()` can safely run in a daemon thread while GTK runs in the main thread:
```python
import threading
import pystray

tray_icon = pystray.Icon('lil-agents', icon_image, menu=tray_menu)
tray_thread = threading.Thread(target=tray_icon.run, daemon=True)
tray_thread.start()

Gtk.main()  # Main thread
```

Any menu action callbacks that update GTK state must use `GLib.idle_add()`.

Alternatively, use `tray_icon.run_detached()` followed by `Gtk.main()` in the main thread.

**Phase:** Phase 4 (system tray).

---

### Pitfall 13: Session Orphan Processes — Claude Subprocess Not Killed on App Exit

**What goes wrong:** User closes the app (clicks the tray icon "Quit" or kills the process). The `claude` subprocess continues running in the background, consuming CPU and memory. Next launch spawns another instance. Over time, many zombie claude processes accumulate.

**Why it happens:** Python process death does not automatically kill subprocesses unless they are in the same process group. If the main process exits abruptly (SIGKILL, crash), `atexit` and signal handlers do not fire.

**Prevention:**
```python
import atexit, signal, os

child_processes = []

def cleanup_children():
    for proc in child_processes:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()

atexit.register(cleanup_children)
signal.signal(signal.SIGTERM, lambda s, f: (cleanup_children(), sys.exit(0)))
```

Also set `start_new_session=False` (default) when spawning to keep the child in the same process group.

**Phase:** Phase 3 (Claude session).

---

### Pitfall 14: ANSI Escape Codes in Claude Output Break JSON Parsing

**What goes wrong:** Claude CLI occasionally emits ANSI color codes (`\x1b[32m`, etc.) mixed into what should be clean NDJSON. `json.loads()` fails on the line containing escape sequences.

**Why it happens:** When stdin/stdout is a PTY (which we need for line-buffering), the child process detects a terminal and enables colored output. The ANSI sequences appear outside or inside JSON strings.

**Prevention:** Set `TERM=dumb` and `NO_COLOR=1` in the subprocess environment:
```python
env = build_clean_env()
env['TERM'] = 'dumb'
env['NO_COLOR'] = '1'
env['FORCE_COLOR'] = '0'
```

As a secondary defense, strip ANSI sequences before JSON parsing:
```python
import re
ANSI_RE = re.compile(r'\x1b\[[0-9;]*[mGKHF]')

def strip_ansi(s: str) -> str:
    return ANSI_RE.sub('', s)
```

**Phase:** Phase 3 (Claude session) — part of the environment setup, not a separate task.

---

## Phase-Specific Warnings

| Phase Topic | Likely Pitfall | Mitigation |
|-------------|---------------|------------|
| Phase 1: Window scaffolding | Transparency fails silently without compositing check | Always gate on `screen.is_composited()` + apply CSS override |
| Phase 1: Window scaffolding | GNOME ignores `window.move()` before window is shown | Call `show_all()` then `move()`, or use `realize()` signal |
| Phase 1: Window scaffolding | DOCK hint reserves screen struts, shifting other windows | Test with `wmctrl -lG` before and after; may need `NOTIFICATION` hint instead |
| Phase 2: Animation loop | `GLib.timeout_add(16)` drifts under load | Use delta-time correction or `add_tick_callback()` |
| Phase 2: Animation loop | Cairo full-redraw CPU spike | Pre-load all frames; use dirty region redraws |
| Phase 3: Claude session | PTY echoes input back (appears twice) | Disable echo with `termios.ECHO` on the slave fd |
| Phase 3: Claude session | Claude hangs silently due to `CLAUDE_CODE_*` env vars | Scrub all `CLAUDECODE*` and `CLAUDE_CODE_*` vars from subprocess env |
| Phase 3: Claude session | Partial NDJSON lines lost | Always use accumulation line buffer, never parse raw chunks |
| Phase 3: Claude session | Subprocess stdout block-buffered | Use PTY or `stdbuf -oL` to force line buffering |
| Phase 3: Claude session | GTK crash from thread | All GTK calls via `GLib.idle_add()`; stdout reader stays in background thread |
| Phase 4: System tray | AppIndicator invisible on clean GNOME | Try both `AppIndicator3` and `AyatanaAppIndicator3`; detect extension status |
| Phase 4: System tray | `pystray.run()` blocks GTK main loop | Run pystray in daemon thread or use `run_detached()` |
| All phases | Binary not found from `.desktop` launch | Use login shell env capture (`bash -l -i -c env`); test from GNOME launcher |
| All phases | Characters disappear after workspace switch | Re-assert `set_keep_above(True)` in `map-event` handler |

---

## Sources

| Source | Confidence | URL |
|--------|-----------|-----|
| Claude Code stdout buffering bug | HIGH | https://github.com/anthropics/claude-code/issues/25670 |
| CLAUDECODE env nested session bug | HIGH | https://github.com/anthropics/claude-agent-sdk-python/issues/573 |
| CLAUDE_CODE_SSE_PORT hang (2.1.71+) | HIGH | https://github.com/danielmiessler/Personal_AI_Infrastructure/issues/931 |
| GTK3 RGBA visual official docs | HIGH | https://docs.gtk.org/gdk3/method.Window.set_opacity.html |
| GTK3 transparency regression (3.10–3.18) | MEDIUM | https://bugs.launchpad.net/terminator/+bug/1599453 |
| PyGObject threading guide | HIGH | https://pygobject.readthedocs.io/en/latest/guide/threading.html |
| GLib.timeout_add precision warning | HIGH | https://docs.gtk.org/glib/func.timeout_add.html |
| AppIndicator Ubuntu 22.04 issues | MEDIUM | https://github.com/ubuntu/gnome-shell-extension-appindicator/issues/451 |
| pystray run_detached docs | HIGH | https://pystray.readthedocs.io/en/latest/faq.html |
| GTK3 window positioning caveats | HIGH | https://docs.gtk.org/gtk3/method.Window.get_position.html |
| PTY for forcing line buffering | HIGH | https://docs.python.org/3/library/pty.html |
| Unix buffering explanation | HIGH | https://www.turnkeylinux.org/blog/unix-buffering |
