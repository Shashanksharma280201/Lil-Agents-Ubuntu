# Feature Landscape

**Domain:** Linux desktop AI companion/assistant app (Ubuntu port of macOS lil-agents)
**Researched:** 2026-04-13
**Source:** Full macOS source audit (/tmp/lil-agents), PROJECT.md, Linux desktop app ecosystem survey

---

## macOS Source → Feature Inventory

The following features were identified by direct code inspection. Every feature in this list has a confirmed macOS implementation reference.

---

## Table Stakes

Features users expect. Missing = app is broken or not a faithful port.

| Feature | Why Expected | Complexity | macOS Source File(s) | Linux Challenge |
|---------|--------------|------------|---------------------|-----------------|
| Two animated characters walk above the taskbar | The entire product premise. No animation = no product. | High | `WalkerCharacter.swift` (walk state machine, position update loop), `LilAgentsController.swift` (CVDisplayLink tick) | HEVC transparent video unavailable; must use sprite sheet via pygame/Cairo in GTK DrawingArea. Walk timing/easing must be re-implemented in Python. |
| Characters flip direction when reversing | Visual correctness: characters face the direction of travel. | Medium | `WalkerCharacter.swift` (`updateFlip()`, `goingRight`, `flipXOffset`) | Use pygame `transform.flip` on sprite sheet frame; must apply per-frame in Cairo draw callback. |
| Characters stay at taskbar level, always-on-top, transparent window | Core desktop integration: characters must live "on" the desktop, not float over apps. | High | `WalkerCharacter.swift` (`setup()`: `.borderless`, `.clear`, `window.level = .statusBar`, `collectionBehavior = .stationary`) | `GDK_WINDOW_TYPE_HINT_DOCK` + `set_keep_above(True)` + `stick()` + `set_decorated(False)`. RGBA visual required for transparency. Compositing must be running (confirmed on target). |
| Click character to open/close popover chat window | Primary UX entry point. Without it the app is not interactive. | Medium | `WalkerCharacter.swift` (`handleClick()`, `openPopover()`, `closePopover()`) | GTK `button-press-event` on DrawingArea. Popover is a separate `Gtk.Window` positioned relative to character window. |
| Popover is 420x310px, compact, themed terminal UI | Size is specified in PROJECT.md as matching macOS. Chat area must feel intentional, not a raw terminal. | Medium | `WalkerCharacter.swift` (`createPopoverWindow()`: explicit `popoverWidth=420`, `popoverHeight=310`) | GTK window with fixed size hint, `set_resizable(False)`. |
| Popover title bar: provider name + chevron dropdown | Users need to know which AI is active and be able to switch. | Medium | `WalkerCharacter.swift` (`createPopoverWindow()`: `titleLabel`, `arrowBtn`, `clickArea`) | GTK HBox with label + button in fixed-height header area. |
| Provider dropdown: switch Claude / Gemini in-popover | Required per PROJECT.md. Multi-provider is a key feature. | Medium | `WalkerCharacter.swift` (`showProviderMenu(_:)`, `providerMenuItemSelected(_:)`) | `Gtk.Menu` or popover menu triggered from title bar button. |
| Provider availability detection (scan PATH for binaries) | Without this, disabled providers remain clickable, causing confusing errors. | Medium | `AgentSession.swift` (`detectAvailableProviders()`), `ShellEnvironment.swift` (`findBinary()`) | Replicate binary scan using `shutil.which` + fallback paths. Run user login shell (`bash -l -i -c env`) to capture full PATH. Remove `CLAUDECODE`/`CLAUDE_CODE_ENTRYPOINT` from subprocess env. |
| Claude CLI session: NDJSON streaming, full agentic mode | Core AI capability. Claude runs with `--dangerously-skip-permissions`, streaming `--output-format stream-json`. | High | `ClaudeSession.swift` (process lifecycle, NDJSON parser, tool use/result callbacks) | Python `subprocess.Popen` with stdin/stdout pipes. Non-blocking readline via `threading.Thread` or `GLib.io_add_watch`. Parse NDJSON identical to macOS. |
| Gemini CLI session: per-turn subprocess, `--yolo` flag | Core AI capability for second provider. | High | `GeminiSession.swift` (per-turn `Process()`, `--yolo --resume latest`, JSONL + plain text fallback) | Same `subprocess` approach but spawn new process per message. Pass `--yolo` and `--resume latest` flags. Filter stderr progress noise (spinner chars, `✓`, `→`). |
| Streaming text display in chat scrollview | Users see words appear as AI types. Stale-feeling if response appears all at once. | Medium | `TerminalView.swift` (`appendStreamingText()`, `endStreaming()`) | GTK `TextView` + `TextBuffer`. Append text from AI thread via `GLib.idle_add`. Auto-scroll on new content. |
| User message display ("> message" prefix) | Visual separation of user vs AI turns. | Low | `TerminalView.swift` (`appendUser()`) | Styled text insertion with `TextTag` for bold/accent color prefix. |
| Tool use display (TOOLNAME + summary line) | Users need to see what agentic actions the AI is taking. | Low | `TerminalView.swift` (`appendToolUse()`, `appendToolResult()`) | Same TextTag approach; two-line format: tool name in accent, summary in dim. |
| Error display (red text) | Users need to know when something failed. | Low | `TerminalView.swift` (`appendError()`) | TextTag with error color. |
| Session persist within popover (replayHistory on reopen) | If user closes and reopens popover, chat history must still be there. | Medium | `WalkerCharacter.swift` (`openPopover()` calls `replayHistory(session.history)`), `ClaudeSession.swift` (`history: [AgentMessage]`) | Store history list in session object; replay on popover reopen. |
| Refresh session button (new session) | Users need a way to start fresh without restarting the app. | Low | `WalkerCharacter.swift` (`refreshSessionFromButton()` → `resetSession()`), title bar refresh button | GTK button in header; calls terminate + recreate session. |
| Copy last response button | Convenience. Users frequently want to copy AI output. | Low | `WalkerCharacter.swift` (`copyLastResponseFromButton()`) → `TerminalView.swift` (`handleSlashCommandPublic("/copy")`) | Use `Gtk.Clipboard.get()` to set text. |
| Click-outside to dismiss popover | Standard popover UX. Without it, the popover is sticky/annoying. | Medium | `WalkerCharacter.swift` (`clickOutsideMonitor` via `NSEvent.addGlobalMonitorForEvents`) | X11: `XQueryPointer` or GDK root window event grab, or monitor `focus-out-event` on popover. Use `GDK_WINDOW_TYPE_HINT_POPUP_MENU` hint for focus-follows-pointer logic. |
| Escape key dismisses popover | Standard UX. | Low | `WalkerCharacter.swift` (`escapeKeyMonitor` on `.keyDown` keyCode 53) | `key-press-event` signal on popover window. |
| Slash commands: /clear, /copy, /help | Discovered from source and README. Users expect in-chat shortcuts. | Low | `TerminalView.swift` (`handleSlashCommand()` switch) | Parse input field text before sending; handle in Python. |
| Thinking bubble above character during AI processing | Core personality feature. Without it, character is silent when busy. | Medium | `WalkerCharacter.swift` (`showBubble()`, `updateThinkingBubble()`, `createThinkingBubble()`, `thinkingPhrases` array, phrase rotation every 3-5s) | Small always-on-top GTK window, positioned above character window. Update phrase on GLib timer. Fade animation with `gtk_widget_set_opacity`. |
| Completion bubble ("done!", "all set!", etc.) after AI turn | Provides feedback when popover is closed. Disappears after 3 seconds. | Low | `WalkerCharacter.swift` (`showCompletionBubble()`, `completionPhrases`, `completionBubbleExpiry`) | Same bubble window; distinct border/text color; expiry timer via `GLib.timeout_add`. |
| Completion sound (random ping from 9 bundled sounds) | Subtle audio feedback. Multiple files, no repeat of last sound. | Low | `WalkerCharacter.swift` (`playCompletionSound()`, `completionSounds`, `lastSoundIndex` anti-repeat) | `pygame.mixer.Sound` with pre-loaded sounds from bundled assets dir. |
| Sound toggle (on/off) | Users may not want audio. | Low | `WalkerCharacter.swift` (`soundsEnabled` static bool), `LilAgentsApp.swift` (`toggleSounds(_:)`) | Boolean flag checked before play. Persisted to config. |
| System tray icon with context menu | Standard Linux desktop app pattern. Primary control surface outside of popover. | Medium | `LilAgentsApp.swift` (`setupMenuBar()`, `statusItem`) | `AppIndicator3` (via `gi.repository.AppIndicator3`) or `Gtk.StatusIcon` (deprecated but still works on Ubuntu 22.04). AppIndicator3 preferred for GNOME. |
| Tray menu: toggle Bruce, toggle Jazz | Per-character visibility control. | Low | `LilAgentsApp.swift` (`toggleChar1/2`, `char1/2Item` menu items with checkmarks) | `Gtk.CheckMenuItem` in tray menu. |
| Tray menu: Provider submenu (all characters) | Global provider switch. | Low | `LilAgentsApp.swift` (`switchProvider(_:)`, provider submenu) | Nested `Gtk.Menu` with radio items. |
| Tray menu: Size submenu (Large/Medium/Small) | Character size preference. | Low | `LilAgentsApp.swift` (`switchCharacterSize(_:)`), `WalkerCharacter.swift` (`CharacterSize` enum: large=200px, medium=150px, small=100px height) | Resize sprite drawing dimensions; reposition window. Radio group in tray submenu. |
| Tray menu: Style/Theme submenu (4 themes) | Visual customization. | Low | `LilAgentsApp.swift` (`switchTheme(_:)`), `PopoverTheme.swift` (Peach, Midnight, Cloud, Moss definitions) | Theme dict in Python with color tuples. Apply on popover recreate. Persisted to config file. |
| Tray menu: Sounds toggle | Duplicate of above — accessible from tray without opening popover. | Low | `LilAgentsApp.swift` (`toggleSounds(_:)`) | Same boolean, same menu item. |
| Tray menu: Quit | Standard. | Low | `LilAgentsApp.swift` (`quitApp()`) | `Gtk.main_quit()`. |
| Settings persistence (provider, size, theme, sounds) | Users expect settings to survive app restart. | Low | `AgentSession.swift` (UserDefaults keys), `WalkerCharacter.swift` (`UserDefaults.standard.string(forKey:)`), `LilAgentsApp.swift` (theme key) | JSON or INI config file at `~/.config/lil-agents/config.json`. No UserDefaults equivalent on Linux. |
| First-run onboarding: "hi!" bubble + welcome popover | Sets expectations for new users. | Low | `LilAgentsController.swift` (`triggerOnboarding()`, `onboardingKey`), `WalkerCharacter.swift` (`openOnboardingPopover()`, `closeOnboarding()`) | Same bubble/popover mechanism; one-time flag in config file. |
| Characters detect GNOME taskbar position to constrain walk area | Characters must walk above the taskbar, not under it or off-screen. | High | `LilAgentsController.swift` (`getDockIconArea()` reads `com.apple.dock` defaults), `LilAgentsController.swift` (`tick()` → passes `dockX`, `dockWidth`, `dockTopY` to each character) | Read GNOME panel/taskbar reserved area via `Wnck.Screen` or `xprop -root _NET_WORKAREA`. Use `_NET_WORKAREA` X11 atom as primary approach. Fall back to reading GNOME Shell panel height heuristic. |
| Characters stay visible across workspace switches | Characters are "sticky" — always present on every virtual desktop. | Low | `WalkerCharacter.swift` (`collectionBehavior = [.moveToActiveSpace, .stationary]`) | `window.stick()` in GTK (calls `_NET_WM_DESKTOP` = 0xFFFFFFFF). |
| Characters hide/show when environment hides them | Clean hide when conditions require it, restore state (popover, bubble) when shown again. | Medium | `WalkerCharacter.swift` (`hideForEnvironment()`, `showForEnvironmentIfNeeded()`, time compensation for paused walk) | Track hidden duration, adjust walk state timer offset. |
| Two distinct characters (Bruce and Jazz) with separate color tinting | Product identity. Must match macOS visuals as closely as possible per PROJECT.md. | Medium | `LilAgentsController.swift` (char1 color `#66B88D` green, char2 color `#FF6600` orange; separate y-offsets, walk timing) | Apply per-character tint to sprite sheet frames via pygame surface blend or Cairo color matrix. |
| Per-character color tinting of popover (Peach theme) | In Peach theme, each character's popover accent color matches its character color. | Low | `WalkerCharacter.swift` (`resolvedTheme` → `PopoverTheme.withCharacterColor()`), `PopoverTheme.swift` (`withCharacterColor()` modifier) | Apply character color to theme dict before rendering popover. Only active in Peach theme. |

---

## Differentiators

Features that make lil-agents special. Not expected by users of typical AI chat apps, but are the core personality/delight.

| Feature | Value Proposition | Complexity | macOS Source File(s) | Linux Challenge |
|---------|-------------------|------------|---------------------|-----------------|
| Two distinct named characters (Bruce + Jazz) with unique personalities via color/timing | Users bond with characters. Two gives social texture (Bruce is greener, quieter start; Jazz is orange, delayed start). | Medium | `LilAgentsController.swift` (separate walk timing params, character colors) | Pure config difference; no new rendering work beyond tint. |
| Playful thinking phrases (26 phrases, rotated every 3-5s) | App feels alive and whimsical while AI works. Competitors show spinners. | Low | `WalkerCharacter.swift` (`thinkingPhrases` static array, `updateThinkingPhrase()` with random timing) | Same array in Python; `GLib.timeout_add` for phrase rotation. |
| Completion phrases ("ta-da!", "voila!", "boom!") | Celebration moment when AI finishes. Distinguishes from utilitarian tools. | Low | `WalkerCharacter.swift` (`completionPhrases`, `showCompletionBubble()`) | Same array; distinct bubble styling. |
| Characters avoid each other (minimum separation of 0.12 position units) | Natural walking behavior; characters don't stack. Subtle but makes them feel like real entities. | Low | `WalkerCharacter.swift` (`startWalk()` sibling separation logic) | Same logic in Python walk state machine. |
| Walk easing (accelerate/cruise/decelerate within video cycle) | Smooth, natural-feeling movement. Choppy movement would feel cheap. | Medium | `WalkerCharacter.swift` (`movementPosition(at:)` piecewise easing function, per-character `accelStart/fullSpeedStart/decelStart/walkStop`) | Replicate easing math in Python. Tied to sprite sheet frame timing. |
| Bubble phrase fade animation (0.2s fade out, 0.25s fade in on phrase change) | Smooth phrase transitions feel polished. Sudden text swaps feel janky. | Low | `WalkerCharacter.swift` (`animatePhraseChange()` using `NSAnimationContext`) | `GLib.timeout_add` with opacity steps or `Gtk.Widget.set_opacity` increments. |
| Four distinct visual themes (Peach, Midnight, Cloud, Moss) | Theme variety lets users personalize. Each theme has a completely different feel (playful vs hacker vs clean vs retro). | Low (themes exist) / High (all must be ported accurately) | `PopoverTheme.swift` (complete color/font definitions for all 4 themes) | Color tuples are straightforward to port. Fonts: SFMono-Bold (Midnight) → `Monospace Bold`; Chicago/Geneva (Moss) → `Monospace`; system font for others. |
| Themed bubble styling (different border colors for thinking vs completion) | Bubble state is visually distinct: thinking = orange/muted, done = green. | Low | `WalkerCharacter.swift` (`showBubble()` passes `isCompletion` to pick `bubbleCompletionBorder` vs `bubbleBorder`) | Two color tuples per theme; pass flag to draw function. |
| Always-visible characters (no window minimize, no dock icon) | Characters are ambient — they live on the desktop without cluttering the taskbar. | Low | `LilAgentsApp.swift` (`NSApp.setActivationPolicy(.accessory)`) | `set_skip_taskbar_hint(True)` + `set_skip_pager_hint(True)` on all app windows. |
| Multiple display support with pinnable screen | Power users with multiple monitors can pin characters to a specific screen. | Medium | `LilAgentsApp.swift` (`switchDisplay(_:)`, `pinnedScreenIndex`), `LilAgentsController.swift` (`activeScreen` computed property, `screenHasDock()`) | Enumerate displays via GDK; read `_NET_WORKAREA` per monitor; walk constraint changes per active screen. |
| Binary-not-found inline install instructions | User-friendly error when CLI is missing, instead of a bare crash. | Low | `AgentSession.swift` (`installInstructions` per provider), `ClaudeSession.swift` (error text on binary not found) | Port install strings to Linux equivalents (curl install for claude, npm for gemini). |
| "New session" indicator in chat on reset | Clear visual signal that session was cleared. | Low | `TerminalView.swift` (`showSessionMessage()` inserts "new session" styled text) | Single styled line insertion in GTK TextView. |

---

## Anti-Features

Features to explicitly NOT build in v1.

| Anti-Feature | Why Avoid | What to Do Instead |
|--------------|-----------|-------------------|
| Speech-to-text input | Adds mic permission complexity, heavy dependencies (speech recognition stack), significant scope. No macOS equivalent to port. | Marked as deferred in PROJECT.md. Ship v1 without it. |
| Wayland support | Wayland has no stable equivalent of `GDK_WINDOW_TYPE_HINT_DOCK` + `set_keep_above` for persistent desktop overlays. Layer Shell protocol exists but requires `gtk4-layer-shell`, which is not pre-installed. Ubuntu 22.04 LTS defaults to X11. | X11 only for v1. Add Wayland as v2 enhancement once layer-shell path is validated. |
| Auto-update (Sparkle equivalent) | No standard equivalent on Linux for self-updating Python apps. Adds distribution complexity. macOS uses SPUStandardUpdaterController — not portable. | Instruct users to re-run install script. Defer packaging (deb/AppImage) to v2. |
| Additional AI providers (Codex, Copilot, OpenCode, OpenClaw) | Codex and Copilot CLIs have uncertain Linux compatibility. OpenCode/OpenClaw are niche. Expands provider-compatibility surface area significantly. | Claude + Gemini cover the two confirmed working CLIs on the target system. Other providers are v2. |
| Settings GUI / preferences window | The macOS app uses menu bar submenus for all settings. A separate preferences window is not in the original design and adds scope. | All settings remain in the tray context menu, same as macOS. |
| Per-character independent provider (different provider per character) | macOS supports per-character provider via `"{name}Provider"` UserDefaults keys, but PROJECT.md sets global provider as v1 requirement. Mixed providers add UI complexity. | Global provider selection only in v1. |
| Packaging (.deb / AppImage) | Distribution packaging is a separate concern from the app itself. First target is personal use. | Ship as a plain Python directory with a run script. Packaging is v2. |
| Windows / macOS builds | Out of scope — this is a Linux port. The macOS original already exists. | Linux (Ubuntu 22.04 + GNOME + X11) only. |
| Ollama / offline model support | Adding a third session type with different subprocess protocol expands scope materially. | v2 enhancement after core parity. |
| Debug overlay (red dock-area indicator line) | macOS source has `setupDebugLine()` / `updateDebugLine()` — a red line showing dock geometry. Development tool only. | Keep as a hidden dev mode (`LAG_DEBUG=1` env var) but not user-visible. |

---

## Feature Dependencies

```
Walk animation loop
  → Character window (transparent, always-on-top, above taskbar)
      → Taskbar geometry detection (_NET_WORKAREA)
          → Walk area constraint

Click on character
  → Popover window creation
      → Session start (Claude or Gemini subprocess)
          → NDJSON/plain-text streaming parser
              → TextView streaming append
              → Tool use display
              → onTurnComplete
                  → Completion sound
                  → Completion bubble

Thinking bubble
  → Session isBusy AND popover closed

Provider dropdown (in-popover)
  → Provider availability detection (binary scan)
      → PATH resolution via login shell env

Settings persistence
  → Tray menu (theme, size, provider, sounds)
  → Per-session popover styling (theme)
  → Character tint (Peach theme only)

First-run onboarding
  → One-time flag in config file
  → Completion bubble mechanism (reused)
  → Popover mechanism (reused, read-only mode)

Multiple display
  → Taskbar geometry detection (per-screen)
  → Pinned screen index in config
```

---

## MVP Recommendation

For v1 feature parity with macOS, all "Table Stakes" features are required. The ordering below reflects implementation dependencies.

**Build first (unblocks everything else):**
1. Transparent always-on-top GTK window at taskbar level (X11 RGBA window)
2. Sprite-sheet walk animation loop via pygame/Cairo (with easing, flip, pause/walk state machine)
3. Taskbar geometry detection (_NET_WORKAREA)
4. Click handler → popover window

**Build second (AI core):**
5. Claude session (subprocess + NDJSON streaming)
6. Gemini session (per-turn subprocess + plain text/JSONL)
7. Streaming text display in GTK TextView
8. Tool use / tool result display
9. Session history replay on popover reopen

**Build third (personality + polish):**
10. Thinking bubble (phrase rotation, themed)
11. Completion bubble + sound
12. Slash commands (/clear, /copy, /help)
13. Copy button + refresh button in popover title bar
14. In-popover provider dropdown

**Build fourth (customization + settings):**
15. All 4 themes (color dicts + font fallbacks)
16. System tray icon + full context menu
17. Settings persistence (JSON config file)
18. Three character sizes
19. Sound toggle

**Build fifth (completeness):**
20. First-run onboarding
21. Characters avoid each other
22. Per-character color tinting (Peach theme)
23. Hide/show for environment
24. Multiple display support

**Defer (post-v1):**
- Speech-to-text
- Wayland support
- Additional providers
- Packaging

---

## Linux-Specific Ecosystem Notes

| Concern | Finding | Confidence |
|---------|---------|------------|
| Animated desktop companions on Linux | Almost no native Linux animated companion apps exist. Desktop Mate (Windows-only), Desktop Mascot Engine (Steam, Windows). Conky-based "Desktop Buddy" is the only notable Linux effort — very basic. lil-agents would be novel in this space on Linux. | MEDIUM (WebSearch) |
| GTK AI chat apps on Linux | Newelle 1.0 (GNOME AI assistant, GTK4+libadwaita) launched Aug 2025. ChatGTK exists. PyGPT on Snap. None have animated desktop characters. | MEDIUM (WebSearch) |
| X11 always-on-top + transparency | Confirmed working via `set_keep_above(True)` + RGBA visual + compositing manager. Compositing confirmed enabled on target system. | HIGH (official GTK3 docs) |
| `_NET_WORKAREA` for taskbar geometry | Standard EWMH atom. Readable via `Xlib` or `python-xlib` or `subprocess xprop`. Returns usable screen area (subtracts taskbar). More reliable than trying to read GNOME Shell panel height directly. | HIGH (EWMH standard) |
| Sound playback | pygame 2.6.1 pre-installed, pygame.mixer confirmed available. `pygame.mixer.Sound` for short clips. No additional dependency needed. | HIGH (confirmed installed) |
| System tray | `AppIndicator3` is available on Ubuntu 22.04 GNOME. `gi.repository.AppIndicator3` works. `Gtk.StatusIcon` is deprecated but functional as fallback. | MEDIUM (Ubuntu 22.04 ecosystem knowledge) |

---

## Sources

- Full macOS source code: `/tmp/lil-agents/LilAgents/` (all `.swift` files audited directly)
- PROJECT.md: `/home/shanks/Music/lil-agents/.planning/PROJECT.md`
- GTK3 official docs: https://docs.gtk.org/gtk3/ (window hints, opacity, positioning)
- WebSearch: Linux desktop companion app ecosystem (2025/2026)
- WebSearch: GTK3 Python X11 always-on-top transparent window patterns
