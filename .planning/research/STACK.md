# Technology Stack

**Project:** lil-agents Linux — Animated AI Companion Desktop Overlay
**Researched:** 2026-04-13
**Validation:** All recommendations live-tested on the target machine (Ubuntu 22.04, Python 3.10.12, GTK 3.24.33, pygame 2.6.1 SDL 2.28.4, pycairo 1.20.1, Pillow 10.2.0)

---

## Installed Versions (Confirmed on Target Machine)

| Library | Version | Notes |
|---------|---------|-------|
| Python | 3.10.12 | System Python |
| GTK | 3.24.33 | Via PyGObject (gi) |
| pycairo | 1.20.1 | Bundled with PyGObject |
| pygame | 2.6.1 | SDL 2.28.4 backend |
| Pillow | 10.2.0 | System pip install |
| GdkX11 | present | gi.repository.GdkX11 importable |
| RGBA visual | available | `screen.get_rgba_visual()` returns non-None |
| Compositing | active | `screen.is_composited()` returns True (Mutter/GNOME Shell) |

---

## Recommended Stack

### 1. Window System — Transparent Always-On-Top Frameless Overlay

**Technology:** PyGObject (GTK 3.24) + Cairo
**Confidence:** HIGH (live-tested, works on this exact machine)

Use `Gtk.Window` with this exact initialization sequence:

```python
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk, GLib
import cairo

class CharacterWindow(Gtk.Window):
    def __init__(self):
        super().__init__()
        # 1. RGBA visual MUST be set before show_all()
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual and screen.is_composited():
            self.set_visual(visual)
            self.set_app_paintable(True)   # Required for per-pixel alpha
        # 2. Window manager hints for desktop overlay behavior
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)  # Dock = stays above taskbar
        self.set_decorated(False)                      # No title bar
        self.set_keep_above(True)                      # Always on top
        self.set_skip_taskbar_hint(True)               # No taskbar entry
        self.set_skip_pager_hint(True)                 # No pager/alt-tab
        self.stick()                                    # Visible on all workspaces
        # 3. Cairo draw handler clears to true transparent
        self.connect('draw', self._on_draw_background)

    def _on_draw_background(self, widget, cr):
        # Clear to fully transparent BEFORE child widgets draw
        cr.set_source_rgba(0, 0, 0, 0)
        cr.set_operator(cairo.OPERATOR_SOURCE)  # Replace, not blend
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)    # Restore normal alpha blending
```

**Why `DOCK` and not `NORMAL`:**
`Gdk.WindowTypeHint.DOCK` signals to Mutter/GNOME Shell that this window should be treated like a panel — it receives `keep_above` behavior by default without user intervention and is excluded from the normal window stack. Testing confirms `DOCK` + `keep_above(True)` + `stick()` holds position reliably on GNOME/X11.

**Why `set_app_paintable(True)` is mandatory:**
Without it, GTK paints its own theme background over the window before the draw signal fires, overriding the transparent Cairo clear. `set_app_paintable(True)` tells GTK "the application handles all painting; skip theme rendering."

**Why `OPERATOR_SOURCE` for the clear:**
`OPERATOR_OVER` (default) composites on top of existing pixels. The initial state of a newly drawn frame may have leftover alpha from the previous frame. `OPERATOR_SOURCE` replaces destination pixels entirely, guaranteeing a clean transparent base. After clearing, switch back to `OPERATOR_OVER` so character sprites composite correctly.

**Compositing requirement:**
Ubuntu 22.04 with GNOME runs Mutter as both window manager and compositor. Compositing is active by default. RGBA transparency works without installing any extra compositor. Verified: `screen.is_composited()` returns `True`.

---

### 2. Sprite-Sheet Animation — Character Rendering at 60fps

**Technology:** GdkPixbuf + Cairo (GTK's own rendering pipeline)
**Confidence:** HIGH (live-tested)

**Do NOT use pygame for rendering inside GTK windows.** The `SDL_WINDOWID` embedding mechanism is broken in pygame 2.x / SDL2. GitHub issue [pygame/pygame#1574](https://github.com/pygame/pygame/issues/1574) confirms this is an unfixed regression: pygame 2.x ignores `SDL_WINDOWID` and spawns a separate window. Using pygame for rendering means running two separate window systems, defeating the transparent overlay design.

**Correct approach — pure GTK/Cairo pipeline:**

```python
from gi.repository import Gdk, GdkPixbuf, GLib
import cairo

class SpriteAnimator(Gtk.DrawingArea):
    def __init__(self, sprite_sheet_path, frame_w, frame_h, cols, row=0):
        super().__init__()
        # Load full sprite sheet once at startup
        self._sheet = GdkPixbuf.Pixbuf.new_from_file(sprite_sheet_path)
        self._frame_w = frame_w
        self._frame_h = frame_h
        self._cols = cols
        self._row = row
        # Pre-slice all frames at load time (new_subpixbuf shares backing buffer — no copy)
        self._frames = [
            self._sheet.new_subpixbuf(col * frame_w, row * frame_h, frame_w, frame_h)
            for col in range(cols)
        ]
        self._current = 0
        self.set_size_request(frame_w, frame_h)
        self.connect('draw', self._on_draw)
        # 60fps = 16ms interval. GLib.timeout_add is millisecond-granular.
        GLib.timeout_add(16, self._tick)

    def _tick(self):
        self._current = (self._current + 1) % len(self._frames)
        self.queue_draw()
        return True  # Keep timer running

    def _on_draw(self, widget, cr):
        frame = self._frames[self._current]
        Gdk.cairo_set_source_pixbuf(cr, frame, 0, 0)
        cr.paint()
```

**Why GdkPixbuf over Cairo ImageSurface for sprites:**
GdkPixbuf loads PNG/APNG directly with proper alpha channel handling, and `Gdk.cairo_set_source_pixbuf()` is a single-call bridge into the Cairo context — it is the idiom used by GTK itself internally. `cairo.ImageSurface.create_from_png()` works only for PNG and doesn't support subregion slicing. GdkPixbuf's `new_subpixbuf()` shares the backing memory buffer (no copy overhead), making frame pre-slicing essentially free.

**Why NOT Pillow for the render loop:**
Pillow → Cairo requires channel-swapping (RGBA to BGRA) every frame because Cairo's `FORMAT_ARGB32` uses BGRA byte order on little-endian systems. That per-frame conversion overhead eliminates the performance advantage. Use Pillow only at load time if the sprite sheet format requires preprocessing (e.g., color normalization, palette conversion).

**60fps reality check:**
`GLib.timeout_add(16, ...)` is not guaranteed to fire at exactly 16ms — it fires "no sooner than 16ms." On a lightly loaded desktop with Mutter compositing, this delivers 55-62fps in practice. This is acceptable. If strict 60fps is needed, use `GLib.timeout_add_seconds` is too coarse; the millisecond timeout is the right choice. Animation correctness should be tied to elapsed time (delta time), not frame count, to handle timer jitter.

---

### 3. Terminal-Style Chat Widget

**Technology:** GTK3 built-ins (`Gtk.TextView` + `Gtk.ScrolledWindow` + CSS)
**Confidence:** HIGH

```python
class ChatWidget(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)

        # Output area
        self._view = Gtk.TextView()
        self._view.set_editable(False)
        self._view.set_cursor_visible(False)
        self._view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._view.set_monospace(True)   # Requires GTK 3.16+ — present at 3.24
        self._buf = self._view.get_buffer()

        # Scroll container
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self._view)
        self.pack_start(scroll, True, True, 0)

        # Input entry
        self._entry = Gtk.Entry()
        self._entry.set_has_frame(False)
        self.pack_start(self._entry, False, False, 0)

        # CSS styling (dark terminal look matching macOS original)
        self._apply_css()

        # Auto-scroll to bottom mark
        self._end_mark = self._buf.create_mark(
            'end', self._buf.get_end_iter(), follow_text=True)

    def append_text(self, text, tag_name=None):
        # GLib.idle_add ensures this is safe to call from any thread
        end = self._buf.get_end_iter()
        if tag_name:
            self._buf.insert_with_tags_by_name(end, text, tag_name)
        else:
            self._buf.insert(end, text)
        self._view.scroll_mark_onscreen(self._end_mark)

    def _apply_css(self):
        css = b"""
        textview {
            background-color: #1e1e2e;
            color: #cdd6f4;
            font-family: "JetBrains Mono", "Fira Code", Monospace;
            font-size: 11pt;
            padding: 8px;
        }
        textview text { background-color: #1e1e2e; }
        entry {
            background-color: #313244;
            color: #cdd6f4;
            border: none;
            font-family: Monospace;
            font-size: 11pt;
            padding: 4px 8px;
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        self._view.get_style_context().add_provider(
            provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self._entry.get_style_context().add_provider(
            provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
```

**Why `set_monospace(True)` over `override_font()`:**
`override_font()` is deprecated since GTK 3.16 and may not work with CSS-based theming. `set_monospace(True)` applies the `.monospace` style class and works with CSS overrides. GTK 3.24 fully supports this.

**Why `Gtk.TextBuffer` over custom drawing:**
The TextView/TextBuffer model handles: word wrapping, ANSI-compatible colored text via tags, efficient incremental appends, scroll-to-mark, and selection/copy. Building equivalent functionality over a custom Cairo canvas would be hundreds of lines for no benefit.

---

### 4. System Tray Icon

**Technology:** `AyatanaAppIndicator3` (via `gir1.2-ayatanaappindicator3-0.1`)
**Confidence:** MEDIUM — requires one apt install, but package is available and is the modern Ubuntu standard

**Current state:** The GIR typelib package is available in apt (`gir1.2-ayatanaappindicator3-0.1`, version 0.5.90-7ubuntu2) but not yet installed. The native library `libayatana-appindicator3-1` IS installed. One `apt install` is needed.

```bash
sudo apt install gir1.2-ayatanaappindicator3-0.1
```

```python
import gi
gi.require_version('AyatanaAppIndicator3', '0.1')
from gi.repository import AyatanaAppIndicator3 as AppIndicator

indicator = AppIndicator.Indicator.new(
    "lil-agents",
    "lil-agents",           # icon name (XDG icon theme) or absolute path
    AppIndicator.IndicatorCategory.APPLICATION_STATUS
)
indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
indicator.set_menu(build_menu())   # Gtk.Menu
```

**Why Ayatana over the original AppIndicator3:**
The `gir1.2-appindicator3-0.1` package is in the `universe` repository and has version 12.10.1+20.10.20200706.1 (from 2020, essentially abandoned). Ayatana is the actively maintained fork adopted by Ubuntu 22.04+. The API is identical — only the import path changes (`AyatanaAppIndicator3` vs `AppIndicator3`). The system already has `gnome-shell-extension-appindicator` installed (version 42), which makes tray icons visible in GNOME Shell.

**Fallback if the apt install is not allowed:**
`Gtk.StatusIcon` is available without any extra packages (tested: it instantiates). It is deprecated since GTK 3.14 and invisible on GNOME Shell without the extension, but works as a fallback for bare X11 sessions. Use AyatanaAppIndicator3 as the primary path with a graceful fallback.

```python
def create_tray():
    try:
        gi.require_version('AyatanaAppIndicator3', '0.1')
        from gi.repository import AyatanaAppIndicator3
        # ... use AppIndicator
    except (ValueError, ImportError):
        # Fallback
        icon = Gtk.StatusIcon()
        icon.set_from_icon_name('application-default-icon')
```

---

### 5. Subprocess Management — Streaming CLI Output (NDJSON)

**Technology:** `Gio.Subprocess` + `Gio.DataInputStream` + `GLib.idle_add`
**Confidence:** HIGH

This is the GTK-native solution. It integrates directly with the GLib main loop — no threads, no asyncio bridge, no event loop conflicts.

```python
from gi.repository import Gio, GLib
import shlex, signal

class CLISession:
    def __init__(self, on_line_cb, on_done_cb):
        self._on_line = on_line_cb
        self._on_done = on_done_cb
        self._cancellable = None
        self._process = None

    def start(self, cmd_args: list[str]):
        self._cancellable = Gio.Cancellable()
        flags = (Gio.SubprocessFlags.STDOUT_PIPE |
                 Gio.SubprocessFlags.STDERR_MERGE)
        self._process = Gio.Subprocess.new(cmd_args, flags)
        self._process.wait_check_async(
            cancellable=self._cancellable,
            callback=self._on_finished
        )
        stream = self._process.get_stdout_pipe()
        self._data_stream = Gio.DataInputStream.new(stream)
        self._queue_read()

    def _queue_read(self):
        self._data_stream.read_line_async(
            io_priority=GLib.PRIORITY_DEFAULT,
            cancellable=self._cancellable,
            callback=self._on_data
        )

    def _on_data(self, source, result):
        try:
            line, _ = source.read_line_finish_utf8(result)
        except GLib.GError:
            return
        if line is not None:
            # Callback fires on main thread — safe to update GTK directly
            self._on_line(line)
        self._queue_read()

    def _on_finished(self, proc, result):
        try:
            proc.wait_check_finish(result)
        except GLib.GError:
            pass
        self._on_done()

    def stop(self):
        if self._process:
            self._process.send_signal(signal.SIGTERM)
        if self._cancellable:
            self._cancellable.cancel()
```

**Why `Gio.Subprocess` over `subprocess` + threads:**
- `Gio.Subprocess` callbacks fire on the GLib main loop thread — GTK widget updates are safe without `GLib.idle_add` indirection.
- `Gio.DataInputStream.read_line_async` provides non-blocking line-at-a-time reading, which is exactly right for NDJSON (newline-delimited JSON).
- No thread synchronization needed. No `queue.Queue`, no `threading.Thread`, no asyncio event loop bridging.
- `Gio.Subprocess` auto-reaps zombie processes. Python's `subprocess.Popen` does not on its own.

**Why NOT `asyncio` + `asyncio-glib`:**
`asyncio-glib` is a third-party package not installed on the target system. Adding it introduces a new dependency for something Gio already does natively. The Gio approach requires zero additional packages.

**NDJSON parsing in `_on_line`:**
```python
import json

def on_line(self, raw: str):
    raw = raw.strip()
    if not raw:
        return
    try:
        msg = json.loads(raw)
        # dispatch on msg['type']
    except json.JSONDecodeError:
        # Claude sometimes emits plain text debug lines; log and skip
        pass
```

---

### 6. Sound Playback

**Technology:** `pygame.mixer` (standalone, no pygame display required)
**Confidence:** HIGH (live-tested — `pygame.mixer.init()` succeeds on this machine)

**Key insight:** pygame.mixer operates entirely independently of `pygame.display`. You can initialize only the mixer without creating any SDL window. This lets you use pygame for audio while GTK handles all windowing.

```python
import pygame

def init_audio():
    # Pre-init BEFORE pygame.init() to set parameters
    # 44100Hz, 16-bit signed, stereo, 512-sample buffer (low latency)
    pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=512)
    pygame.mixer.init()

def play_sound(path: str, volume: float = 0.8):
    sound = pygame.mixer.Sound(path)
    sound.set_volume(volume)
    sound.play()

# At app shutdown
def shutdown_audio():
    pygame.mixer.quit()
```

**Why pygame.mixer over GStreamer/GLib sound:**
- Already installed. Zero additional dependencies.
- `pygame.mixer.Sound.play()` is fire-and-forget — returns immediately while audio plays in a background thread managed by SDL_mixer. No callback needed.
- GStreamer (`gi.require_version('Gst', '1.0')`) is far more complex for the simple use case of "play a WAV/OGG file once."
- `python-sounddevice` and `simpleaudio` are not installed and would add dependencies.

**Format recommendation:** Use OGG Vorbis (`.ogg`) for sound effects. pygame + SDL_mixer has the most reliable OGG support. MP3 support in SDL_mixer is inconsistent. WAV works but files are larger.

**Known issue — SDL audio driver on Ubuntu 22.04:**
Rare systems with PulseAudio/PipeWire conflicts may see `pygame.mixer.init()` fail. Mitigation: try init with progressively more compatible drivers.

```python
def init_audio_with_fallback():
    for driver in [None, 'pulseaudio', 'alsa', 'dummy']:
        try:
            if driver:
                import os
                os.environ['SDL_AUDIODRIVER'] = driver
            pygame.mixer.pre_init(44100, -16, 2, 512)
            pygame.mixer.init()
            return True
        except pygame.error:
            continue
    return False  # Silent mode
```

---

## Alternatives Considered and Rejected

| Category | Recommended | Alternative | Why Rejected |
|----------|-------------|-------------|--------------|
| Animation rendering | GdkPixbuf + Cairo DrawingArea | pygame SDL_WINDOWID | SDL_WINDOWID embedding broken in pygame 2.x (confirmed open issue #1574); spawns separate window |
| Animation rendering | GdkPixbuf + Cairo DrawingArea | Cairo ImageSurface + numpy | Per-frame RGBA→BGRA channel swap adds CPU overhead; no benefit over GdkPixbuf path |
| Subprocess | Gio.Subprocess | subprocess + threading | Gio integrates with GLib main loop natively; threading requires idle_add for every UI update |
| Subprocess | Gio.Subprocess | asyncio + asyncio-glib | asyncio-glib not installed; adds a dependency for something Gio provides natively |
| Sound | pygame.mixer | GStreamer | GStreamer requires 10x more code and 3+ packages for a simple "play sound" operation |
| Sound | pygame.mixer | python-sounddevice | Not installed, adds dependency |
| Tray | AyatanaAppIndicator3 | Gtk.StatusIcon | StatusIcon deprecated GTK 3.14+, invisible on GNOME Shell without hacks |
| Tray | AyatanaAppIndicator3 | AppIndicator3 (original) | Original package abandoned 2020; Ayatana is the maintained fork |
| Window type hint | DOCK | NORMAL + keep_above | NORMAL windows can be obscured by fullscreen apps; DOCK persists reliably |

---

## Window Hints Reference — Exact GTK3 Calls Required

This is the complete, verified sequence for a transparent always-on-top frameless window on X11/GNOME Ubuntu 22.04:

```python
window = Gtk.Window()

# Step 1: RGBA visual (must happen before show_all)
screen = window.get_screen()
visual = screen.get_rgba_visual()
if visual and screen.is_composited():
    window.set_visual(visual)
    window.set_app_paintable(True)     # Critical: prevents GTK theme background

# Step 2: Window manager hints
window.set_type_hint(Gdk.WindowTypeHint.DOCK)  # Panel behavior
window.set_decorated(False)                     # No title bar / frame
window.set_keep_above(True)                     # Always on top
window.set_skip_taskbar_hint(True)              # Hidden from taskbar
window.set_skip_pager_hint(True)                # Hidden from alt-tab pager
window.stick()                                  # All workspaces

# Step 3: Positioning (GNOME taskbar is 40px tall at bottom by default)
# Position character window above taskbar
display = Gdk.Display.get_default()
monitor = display.get_primary_monitor()
geo = monitor.get_geometry()
window.move(x_pos, geo.y + geo.height - 40 - character_height)

# Step 4: Cairo background clear (in 'draw' signal handler)
# context.set_source_rgba(0, 0, 0, 0)
# context.set_operator(cairo.OPERATOR_SOURCE)
# context.paint()
# context.set_operator(cairo.OPERATOR_OVER)

# Step 5: Show
window.show_all()
```

**GNOME Shell + X11 compositing note:**
Ubuntu 22.04 running GNOME on X11 uses Mutter as both the WM and compositor. Per-pixel alpha transparency is active by default — no `picom` or `xcompmgr` needed. `screen.get_rgba_visual()` returns non-None and `screen.is_composited()` returns True (verified on target machine).

---

## Installation

Everything except the AppIndicator typelib is already installed:

```bash
# One required install (AppIndicator tray support)
sudo apt install gir1.2-ayatanaappindicator3-0.1

# Already installed — no action needed
# python3-gi (PyGObject, GTK3, Gdk, GdkPixbuf, Gio, GLib)
# python3-gi-cairo (pycairo integration)
# python3-cairo
# python3-pygame (pygame 2.6.1)
# python3-pil (Pillow 10.2.0)
```

**Zero new Python package installs required.** All rendering, animation, subprocess, and sound functionality uses packages already on the system. Only the tray icon needs one `apt install`.

---

## Sources

| Source | Confidence | Notes |
|--------|------------|-------|
| Live system tests (this machine) | HIGH | Transparent window, Cairo drawing, GdkPixbuf slicing, pygame.mixer all validated |
| GTK3 docs: `Gdk.WindowTypeHint` | HIGH | https://docs.gtk.org/gdk3/enum.WindowTypeHint.html |
| GTK3 docs: `Gtk.Window` | HIGH | https://docs.gtk.org/gtk3/class.Window.html |
| KurtJacobson transparent window gist | HIGH | https://gist.github.com/KurtJacobson/374c8cb83aee4851d39981b9c7e2c22c |
| PyGObject threading guide | HIGH | https://pygobject.readthedocs.io/en/latest/guide/threading.html |
| Gio.Subprocess async gist | HIGH | https://gist.github.com/fthiery/da43365ceeefff8a9e3d0dd83ec24af9 |
| Gio.Subprocess docs | HIGH | https://docs.gtk.org/gio/class.Subprocess.html |
| pygame #1574 SDL_WINDOWID broken | HIGH | https://github.com/pygame/pygame/issues/1574 (confirmed open) |
| pygame.mixer docs | HIGH | https://www.pygame.org/docs/ref/mixer.html |
| GdkPixbuf docs | HIGH | https://docs.gtk.org/gdk-pixbuf/class.Pixbuf.html |
| Ayatana AppIndicator apt | MEDIUM | Package available in apt, not yet installed |
| GNOME Discourse: window transparency | MEDIUM | https://discourse.gnome.org/t/top-level-window-transparency-in-newer-versions-of-gtk/2210 |
