# Architecture Patterns

**Domain:** Linux desktop AI companion app (lil-agents Ubuntu port)
**Researched:** 2026-04-13
**Source:** Full macOS Swift/AppKit source at `/tmp/lil-agents` + verified GTK3/GLib/X11 patterns

---

## macOS-to-Python Module Mapping

Every macOS component has a direct Python equivalent. File names are chosen to match
the Swift originals as closely as possible so the port diff is obvious.

| macOS Swift File | Python Module | Responsibility |
|-----------------|---------------|----------------|
| `LilAgentsApp.swift` | `main.py` | Entry point, `Gtk.Application` subclass, bootstraps controller |
| `LilAgentsController.swift` | `controller.py` | Central coordinator, GLib tick loop, taskbar geometry, visibility logic |
| `WalkerCharacter.swift` | `character.py` | Per-character state machine: walk, pause, popover, bubble, session wiring |
| `CharacterContentView.swift` | `character_window.py` | Transparent GTK window with `DrawingArea`; alpha hit-test for clicks |
| `AgentSession.swift` | `agent_session.py` | `AgentSession` ABC + `AgentProvider` enum; `AgentMessage` dataclass |
| `ClaudeSession.swift` | `claude_session.py` | Claude CLI subprocess, NDJSON streaming, turn lifecycle |
| `GeminiSession.swift` | `gemini_session.py` | Gemini CLI subprocess, per-turn process spawn, JSONL + plain-text fallback |
| `ShellEnvironment.swift` | `shell_env.py` | Login-shell PATH resolution, binary discovery, process env sanitization |
| `TerminalView.swift` | `terminal_view.py` | GTK popover content: scrolled `TextView` + `Entry`; Markdown rendering |
| `PopoverTheme.swift` | `theme.py` | Four theme presets (Peach/Midnight/Cloud/Moss), color/font dataclass |
| `DockVisibility.swift` | `taskbar_geometry.py` | X11/GDK workarea query, taskbar height/position, show/hide heuristics |
| *(no equivalent)* | `config.py` | JSON config persistence (`~/.config/lil-agents/config.json`), replaces UserDefaults |
| *(no equivalent)* | `sound.py` | pygame mixer wrapper; plays completion pings; respects sounds-enabled flag |
| *(no equivalent)* | `tray_icon.py` | `AppIndicator3` / `Gtk.StatusIcon` system tray; settings menu |
| *(sprite sheet asset)* | `assets/` | Sprite sheets for Bruce and Jazz; completion sound `.mp3` / `.wav` files |

---

## Recommended Architecture

```
main.py
  |
  +--> Gtk.Application
         |
         +--> controller.py  (LilAgentsController)
                |   GLib.timeout_add(16ms) --> tick()
                |
                +--> taskbar_geometry.py   (read once, refresh on screen-change)
                |
                +--> character.py x2  (Bruce, Jazz)
                |      |
                |      +--> character_window.py   (transparent Gtk.Window + DrawingArea)
                |      |       Cairo sprite-sheet draw on expose
                |      |       Alpha hit-test on button-press-event
                |      |
                |      +--> bubble_window.py      (thinking/completion speech bubble)
                |      |       Separate frameless Gtk.Window, mouse-events ignored
                |      |
                |      +--> popover_window.py     (420x310 terminal popover Gtk.Window)
                |             |
                |             +--> terminal_view.py   (Gtk.TextView scroll + Gtk.Entry)
                |             |
                |             +--> agent_session.py / claude_session.py / gemini_session.py
                |                    |
                |                    +--> shell_env.py  (binary discovery + env)
                |                    |
                |                    +--> [background thread] reads subprocess stdout pipe
                |                           GLib.idle_add() -> UI callbacks on main thread
                |
                +--> tray_icon.py   (AppIndicator3 system tray icon + menu)
                |
                +--> config.py      (JSON file persistence)
                |
                +--> sound.py       (pygame.mixer completion pings)
```

---

## Component Boundaries and Data Flow

### Direction conventions

- **Downward arrow (-->)**: creation or ownership
- **Callback arrow (~>)**: async event, always delivered on GTK main thread
- **Read arrow (->)**: reads data from

### controller.py (LilAgentsController)

Owns both `WalkerCharacter` instances. Called by `GLib.timeout_add` every 16 ms
(replacing `CVDisplayLink`). On each tick:

1. Calls `taskbar_geometry.py` to get `(taskbar_x, taskbar_width, taskbar_top_y)`.
2. Calls `character.update()` on each visible character.
3. Re-orders GTK window stacking by X position (replacing `NSWindow.Level`).

The controller does NOT know about sessions, popovers, or themes — those belong
entirely to the character.

### character.py (WalkerCharacter)

State machine with three top-level states:

```
WALKING  <--> PAUSED  <--> IDLE_FOR_POPOVER
```

Each state transition is purely driven by elapsed time (GLib tick) or user click.
The character owns:
- Its `character_window.py` (always alive)
- Its `bubble_window.py` (created on demand, reused)
- Its `popover_window.py` (created on demand, destroyed on close)
- Its `agent_session.py` instance (persists across popover open/close, destroyed on refresh)

Data flow out of character to session:
```
user types in Entry -> terminal_view.on_send -> character.send_message() -> session.send()
```

Data flow from session back to UI (all via GLib.idle_add, always main thread):
```
session._read_thread -> GLib.idle_add(character._on_text)         -> terminal_view.append_streaming_text()
session._read_thread -> GLib.idle_add(character._on_turn_complete) -> terminal_view.end_streaming()
                                                                      character.show_completion_bubble()
                                                                      sound.play_ping()
session._read_thread -> GLib.idle_add(character._on_tool_use)     -> terminal_view.append_tool_use()
session._read_thread -> GLib.idle_add(character._on_tool_result)  -> terminal_view.append_tool_result()
session._read_thread -> GLib.idle_add(character._on_error)        -> terminal_view.append_error()
session._read_thread -> GLib.idle_add(character._on_process_exit) -> terminal_view.append_error("session ended")
```

### agent_session.py / claude_session.py

**Process model: long-lived subprocess** (Claude) or **per-turn subprocess** (Gemini):

- **ClaudeSession**: single `subprocess.Popen` persists for the session lifetime.
  Writes JSON lines to stdin; reads NDJSON from stdout in a daemon `threading.Thread`.
  On each readable chunk → `GLib.idle_add(callback)` back to main thread.

- **GeminiSession**: spawns a new `subprocess.Popen` on every `send()` call
  (matching the macOS behaviour: `gemini --yolo -p "..."`, with `--resume latest`
  on subsequent turns). Same daemon-thread + `GLib.idle_add` pattern.

The thread NEVER touches GTK directly. It only puts data into callbacks passed
through `GLib.idle_add`.

### taskbar_geometry.py (DockVisibility equivalent)

Replaces `com.apple.dock` UserDefaults + `NSScreen.visibleFrame` with:

```python
from gi.repository import Gdk

def get_taskbar_geometry():
    display = Gdk.Display.get_default()
    monitor = display.get_primary_monitor()      # or find monitor with minimum workarea top
    geo     = monitor.get_geometry()             # full screen rect
    work    = monitor.get_workarea()             # screen minus panels

    taskbar_height = (geo.y + geo.height) - (work.y + work.height)  # bottom panel height
    taskbar_top_y  = work.y + work.height                            # pixel row where taskbar starts
    # Taskbar runs full screen width (GNOME bottom panel)
    taskbar_x      = geo.x
    taskbar_width  = geo.width
    return taskbar_x, taskbar_width, taskbar_top_y, taskbar_height
```

`Gdk.Monitor.get_workarea()` reads `_NET_WORKAREA` via X11 under the hood on X11
sessions. This is the standard EWMH mechanism, supported by GNOME/mutter on Ubuntu
22.04 X11. Confidence: HIGH (official GDK docs + EWMH spec).

Character walk zone is `taskbar_width - character_display_width`, same formula as macOS.

### character_window.py (CharacterContentView equivalent)

A borderless, transparent, always-on-top `Gtk.Window` with a `Gtk.DrawingArea`:

```python
win = Gtk.Window()
win.set_type_hint(Gdk.WindowTypeHint.DOCK)   # prevents taskbar entry, no WM decorations
win.set_keep_above(True)
win.stick()                                   # visible on all virtual desktops
win.set_decorated(False)
win.set_skip_taskbar_hint(True)
win.set_skip_pager_hint(True)
win.set_app_paintable(True)
screen = win.get_screen()
visual = screen.get_rgba_visual()
if visual:
    win.set_visual(visual)                    # enable per-pixel alpha (compositing required)
```

**Sprite sheet rendering** (replacing AVPlayerLayer / HEVC video):
- Load sprite sheet PNG with `cairo.ImageSurface.create_from_png()` at startup.
- On `DrawingArea.draw` signal: clip to current frame rect, draw with `cr.set_source_surface()`.
- Animation frame advances in the GLib tick (16 ms), calls `drawing_area.queue_draw()`.
- Flip direction handled via `cr.scale(-1, 1)` + `cr.translate(-width, 0)` (matching macOS `CATransform3DMakeScale(-1,1,1)`).

**Alpha hit testing** (replacing `CGWindowListCreateImage`):
- On `button-press-event`: sample the pixel at click coordinates from the in-memory
  sprite surface (not a screen capture — we know the sprite content).
- If alpha < 30/255 at that pixel → ignore click (pass through). Use
  `cairo.ImageSurface.get_data()` to read pixel bytes.
- Fallback: accept click if within centre 60% of bounding rect.

### terminal_view.py (TerminalView equivalent)

A composite GTK widget built from:
- `Gtk.ScrolledWindow` containing a `Gtk.TextView` (read-only, selectable, rich text)
- `Gtk.Entry` at the bottom (input field)
- Title bar strip (`Gtk.Box`) above with provider label, dropdown arrow, refresh and copy buttons

**Rich text** is rendered with `Pango` attributes and `Gtk.TextBuffer` tags. The
macOS `NSAttributedString` operations map to `TextBuffer.insert_with_tags()` calls.
Markdown rendering logic is a direct port of `TerminalView.renderMarkdown()`.

**Thread safety**: `terminal_view.py` is ONLY ever called from the GTK main thread.
All callbacks from sessions arrive via `GLib.idle_add()` before reaching this class.

### theme.py (PopoverTheme equivalent)

A Python dataclass holding the same fields as the Swift struct. Four presets:
Peach, Midnight, Cloud, Moss — with identical colour values ported from the Swift
source. Fonts default to system monospace (Midnight) or system sans (others).
On Ubuntu, use `Pango.FontDescription` instead of `NSFont`.

Theme is global; all windows read `theme.current`. `theme.current` reads from
`config.py` (JSON file instead of UserDefaults).

### config.py (UserDefaults equivalent)

Persists to `~/.config/lil-agents/config.json`. Keys match macOS UserDefaults keys
where possible:

| macOS UserDefaults key | config.py key | Type |
|------------------------|---------------|------|
| `"{name}Provider"` | `characters.{name}.provider` | str |
| `"{name}Size"` | `characters.{name}.size` | str |
| `"selectedThemeName"` | `theme` | str |
| `"selectedProvider"` | `default_provider` | str |
| *(new)* | `sounds_enabled` | bool |
| `"hasCompletedOnboarding"` | `onboarding_complete` | bool |

### sound.py

Thin wrapper around `pygame.mixer`. Loads ping `.mp3` files from `assets/sounds/`
at startup with `pygame.mixer.Sound`. On `play_ping()`, picks a random file
excluding the last played index (matching macOS pattern).

`pygame.mixer.init()` is called once at startup; `pygame` is already installed on
the target system. Plays are fire-and-forget (non-blocking).

### tray_icon.py

Uses `AppIndicator3` (libappindicator) which is the standard GNOME tray mechanism
on Ubuntu 22.04. Fallback: `Gtk.StatusIcon` if AppIndicator3 is unavailable.

Menu items mirror macOS menu bar:
- Toggle characters visible/hidden
- Switch provider (global)
- Switch character size
- Switch theme
- Toggle sounds
- Separator
- Quit

---

## GTK Threading Model

This is the most critical correctness constraint in the entire port.

**Rule: all GTK/GDK calls must happen on the main thread.**

The macOS Swift code achieved this via `DispatchQueue.main.async`. The Python
equivalent is `GLib.idle_add()`.

```
Main thread (GTK event loop)
  |
  |--> GLib.timeout_add(16, tick)      -- animation timer, fires on main thread
  |--> GLib.idle_add(callback, data)   -- route subprocess output to UI
  |
  `-- All Gtk.Widget calls live here

Background thread (one per session, daemon=True)
  |
  |--> reads subprocess.stdout (blocking readline loop)
  `--> GLib.idle_add(...)  <-- ONLY allowed GTK-adjacent call from this thread
```

Never call `widget.queue_draw()`, `textbuffer.insert()`, `window.show()`, or
any other GTK function from the background reader thread. The pattern is:

```python
# In background reader thread:
def _read_loop(self):
    for line in self._proc.stdout:
        data = self._parse(line)
        GLib.idle_add(self._deliver_to_ui, data)

# On main thread (called by GLib.idle_add):
def _deliver_to_ui(self, data):
    self.on_text and self.on_text(data)
    return False  # False removes the idle source after one call
```

`GLib.idle_add` is explicitly documented as thread-safe in PyGObject. Confidence: HIGH.

---

## Taskbar Geometry: X11 vs macOS Dock

| macOS | Linux (Ubuntu 22.04 GNOME X11) |
|-------|-------------------------------|
| `UserDefaults(suiteName: "com.apple.dock")` reads `tilesize`, `persistent-apps`, etc. | `Gdk.Monitor.get_workarea()` reads `_NET_WORKAREA` from X11 root window |
| Dock width calculated from icon count + tilesize | Taskbar spans full screen width; walk zone is screen width |
| `screen.visibleFrame.origin.y` = dock top | `workarea.y + workarea.height` = taskbar top Y |
| Dock autohide detected via `"autohide"` defaults key | GNOME auto-hide: workarea == screen area; detect by checking if taskbar_height == 0 |
| `DockVisibility.shouldShowCharacters()` | `taskbar_geometry.should_show_characters()`: show if `taskbar_height > 0`, or if autohide and primary monitor |

**Walk zone difference**: On macOS, characters are constrained to the Dock icon area
(a fraction of the screen width). On Linux/GNOME, the bottom panel spans the full
screen width, so the walk zone is `screen_width - character_display_width`. This
is actually simpler and gives characters more room to roam.

---

## Window Stacking (replacing NSWindow.Level)

macOS uses `NSWindow.Level.statusBar + i` where `i` is sort order by X position.
GTK on X11 does not have named levels, but we achieve the same effect:

1. Both character windows: `GDK_WINDOW_TYPE_HINT_DOCK` + `set_keep_above(True)`
2. Popover window: `GDK_WINDOW_TYPE_HINT_NORMAL` + `set_keep_above(True)` +
   `set_transient_for(character_window)` — ensures popover floats above characters
3. Bubble window: `GDK_WINDOW_TYPE_HINT_TOOLTIP` + `set_keep_above(True)` +
   `set_accept_focus(False)` (mouse events ignored, matching macOS `ignoresMouseEvents`)

All windows call `win.stick()` (all virtual desktops) and `win.set_skip_taskbar_hint(True)`.

---

## Click-Outside Detection (replacing NSEvent.addGlobalMonitorForEvents)

macOS uses a global event monitor to detect clicks outside the popover.
GTK has no equivalent global event monitor. On X11 we use pointer grabbing:

```python
# When popover opens: grab pointer on an invisible full-screen overlay window
# OR use Gdk.Window.add_filter() with XGrabPointer
# Simplest approach: connect "focus-out-event" on popover + "button-press-event" on character window
```

Recommended approach: Connect `focus-out-event` on the popover window. When the
popover loses focus (user clicks elsewhere), close it. This covers the common case.
For clicks on the character itself, the `character_window` button-press handler
handles the toggle (same as macOS `handleClick()`).

Escape key: Connect `key-press-event` on the popover window; check `Gdk.KEY_Escape`.

---

## Suggested Build Order

Each phase depends on completion of previous phases. This order minimises
integration risk by building foundational infrastructure before visible features.

```
Phase 1: Foundation (no UI)
  config.py          -- needs nothing
  shell_env.py       -- needs nothing
  agent_session.py   -- needs nothing (ABC + dataclasses only)

Phase 2: Session Layer (background logic)
  claude_session.py  -- needs: shell_env.py, agent_session.py
  gemini_session.py  -- needs: shell_env.py, agent_session.py
  sound.py           -- needs: nothing (pygame only)

Phase 3: Geometry + Window Infrastructure
  taskbar_geometry.py    -- needs: GTK/GDK only
  character_window.py    -- needs: taskbar_geometry.py, sprite assets
  bubble_window.py       -- needs: theme.py, character_window.py (position ref)
  theme.py               -- needs: config.py

Phase 4: Character + Controller (visible walking)
  controller.py          -- needs: taskbar_geometry, character, config
  character.py           -- needs: character_window, bubble_window, agent_session, theme
  main.py                -- needs: controller, config

Phase 5: Popover + Terminal
  terminal_view.py       -- needs: theme.py
  popover_window.py      -- needs: terminal_view, theme, character (position ref)
  [wire popover into character.py]

Phase 6: Tray Icon + Settings
  tray_icon.py           -- needs: config, theme, controller (toggle visibility)
```

### Dependency graph (bottom = built first)

```
main.py
  |
  v
controller.py ------> taskbar_geometry.py
  |                   (GDK / X11)
  |
  v
character.py -------> character_window.py
  |                     (GTK Window + Cairo + sprite sheets)
  |
  +---> bubble_window.py ---> theme.py ---> config.py
  |
  +---> popover_window.py
  |       |
  |       +---> terminal_view.py
  |       +---> agent_session.py (ABC)
  |               |
  |               +---> claude_session.py ---> shell_env.py
  |               +---> gemini_session.py ---> shell_env.py
  |
  +---> sound.py (independent)

tray_icon.py ---> config.py, controller.py (independent from character internals)
```

---

## Anti-Patterns to Avoid

### Anti-Pattern 1: Calling GTK from Background Thread
**What:** `textbuffer.insert(...)` or `window.queue_draw()` called directly from the
subprocess reader thread.
**Why bad:** Race conditions, crashes, display corruption. GTK is not thread-safe.
**Instead:** `GLib.idle_add(lambda: textbuffer.insert(...))` — always route UI
mutations through the main loop.

### Anti-Pattern 2: Blocking the Main Thread on Subprocess I/O
**What:** `proc.communicate()` or synchronous `proc.stdout.read()` on the main thread
while the GTK event loop is running.
**Why bad:** Freezes the entire UI; GLib timer ticks cannot fire; animation stops.
**Instead:** Daemon background thread + `GLib.idle_add()` as described above.

### Anti-Pattern 3: Using `Gtk.Window` Type POPUP for Character Windows
**What:** Creating character windows with `Gtk.WindowType.POPUP`.
**Why bad:** POPUP windows bypass the WM entirely, cannot receive focus, and behave
unpredictably with compositing. GDK_WINDOW_TYPE_HINT_DOCK is correct for dock-level
overlay windows on X11.
**Instead:** `Gtk.WindowType.TOPLEVEL` + `set_type_hint(Gdk.WindowTypeHint.DOCK)`.

### Anti-Pattern 4: Re-reading `_NET_WORKAREA` Every Tick
**What:** Calling `monitor.get_workarea()` inside the 16 ms GLib timer.
**Why bad:** X11 property reads involve a round-trip to the X server; at 60 fps
this adds measurable overhead.
**Instead:** Cache geometry on startup; refresh on `Gdk.Screen.monitors-changed`
signal and on `GDK_EVENT_CONFIGURE`.

### Anti-Pattern 5: One GTK Window Per Bubble Creation
**What:** Creating and destroying a `Gtk.Window` every time a thinking bubble
appears or disappears.
**Why bad:** Window create/destroy is expensive on X11 (involves round-trips);
causes visual flicker.
**Instead:** Create bubble and popover windows once, reuse them. Show with
`window.show_all()` / hide with `window.hide()`.

---

## Scalability Considerations

| Concern | Current scope (2 characters, 1 user) | Future |
|---------|--------------------------------------|--------|
| Session threads | 2 daemon threads (one per open session) | Acceptable; no pooling needed |
| Sprite memory | Two PNG sprite sheets ~300-500 KB each | Load once at startup, hold in RAM |
| Config I/O | Read once at startup, write on change | Acceptable; not hot path |
| Tray menu | Rebuilt on open | Acceptable for infrequent access |

---

## Sources

- macOS source: `/tmp/lil-agents/LilAgents/` (full source read and analysed)
- GDK `get_workarea()`: https://docs.gtk.org/gdk3/method.Monitor.get_workarea.html (HIGH confidence)
- GTK threading: https://pygobject.readthedocs.io/en/latest/guide/threading.html (HIGH confidence)
- GLib.timeout_add: https://docs.gtk.org/glib/func.timeout_add.html (HIGH confidence)
- Transparent GTK3 window: https://gist.github.com/KurtJacobson/374c8cb83aee4851d39981b9c7e2c22c (MEDIUM confidence — gist, X11 specific, confirmed working by GNOME Discourse references)
- `_NET_WORKAREA` / EWMH: xprop community examples + GDK internals (HIGH confidence — EWMH is the standard for all GNOME/mutter versions)
- `GDK_WINDOW_TYPE_HINT_DOCK` on X11: GNOME Discourse + GTK docs (MEDIUM confidence — well-known pattern, warrants an early test)
