# Requirements: lil-agents Linux

**Defined:** 2026-04-13
**Core Value:** Two animated characters always visible on the desktop — one click opens a fully agentic AI assistant that does real work on the system, matching the macOS original exactly.

---

## v1 Requirements

### Window Infrastructure

- [ ] **WIN-01**: App displays two transparent, frameless, always-on-top character windows that do not appear in taskbar or window switcher
- [ ] **WIN-02**: Character windows are positioned above the GNOME taskbar using `_NET_WORKAREA` geometry detection
- [ ] **WIN-03**: Character windows remain visible across all virtual desktops (sticky)
- [ ] **WIN-04**: Character windows support per-pixel alpha (click passes through transparent areas)
- [ ] **WIN-05**: App detects compositing availability and gracefully handles non-composited environments

### Character Animation

- [ ] **ANIM-01**: Bruce and Jazz characters walk back and forth above the taskbar continuously using sprite-sheet animation
- [ ] **ANIM-02**: Characters face the direction of travel (flip horizontally when reversing)
- [ ] **ANIM-03**: Walking uses piecewise easing (accelerate / cruise / decelerate) matching macOS timing parameters
- [ ] **ANIM-04**: Characters pause between walks for random intervals (5-12 seconds)
- [ ] **ANIM-05**: Bruce and Jazz have distinct color tints (Bruce: #66B88D green, Jazz: #FF6600 orange)
- [ ] **ANIM-06**: Characters maintain minimum separation (0.12 position units) and avoid stacking
- [ ] **ANIM-07**: Three character sizes available: Large (200px), Medium (150px), Small (100px)
- [ ] **ANIM-08**: Animation frame timing uses delta-time correction for consistent speed across frame rate variations

### AI Session — Claude

- [ ] **CLAUDE-01**: App spawns Claude CLI (`claude`) as a long-lived subprocess with `--output-format stream-json --input-format stream-json --verbose --dangerously-skip-permissions`
- [ ] **CLAUDE-02**: Claude CLI is located by scanning login-shell PATH (spawning `bash -l -i -c env`) with fallbacks to `~/.local/bin`, `/usr/local/bin`
- [ ] **CLAUDE-03**: Claude subprocess uses PTY to force line-buffered stdout streaming (bypasses confirmed block-buffering bug)
- [ ] **CLAUDE-04**: All Claude Code session env vars (`CLAUDECODE`, `CLAUDE_CODE_ENTRYPOINT`, etc.) are stripped from subprocess environment before launch
- [ ] **CLAUDE-05**: App parses Claude NDJSON stream: `system/init`, `assistant` (text + tool_use blocks), `user` (tool_result), `result` message types
- [ ] **CLAUDE-06**: Tool use events are displayed in chat (tool name + summary line)
- [ ] **CLAUDE-07**: Tool result events are displayed in chat (summary, with error styling on failure)
- [ ] **CLAUDE-08**: Turn completion (`result` message) fires `onTurnComplete` callback
- [ ] **CLAUDE-09**: Session history (user + assistant + tool messages) persists in memory for replay on popover reopen

### AI Session — Gemini

- [ ] **GEM-01**: App spawns Gemini CLI (`gemini`) as a new subprocess per user message with `--yolo --resume latest` flags
- [ ] **GEM-02**: Gemini CLI is located via same login-shell PATH scan as Claude
- [ ] **GEM-03**: App handles both JSONL and plain-text Gemini output formats
- [ ] **GEM-04**: Gemini stderr spinner/progress noise is filtered before display
- [ ] **GEM-05**: Gemini turn completion fires `onTurnComplete` callback when subprocess exits

### Provider Management

- [ ] **PROV-01**: App detects available providers at startup by scanning login-shell PATH for `claude` and `gemini` binaries
- [ ] **PROV-02**: Unavailable providers are shown as disabled (greyed out) in all provider menus
- [ ] **PROV-03**: Switching provider terminates current session and clears popover
- [ ] **PROV-04**: When a CLI binary is not found, the chat displays human-readable install instructions for that provider

### Popover Chat UI

- [ ] **POP-01**: Clicking a character opens a 420×310px compact terminal-style popover window positioned above the character
- [ ] **POP-02**: Popover has a themed title bar (28px) showing provider name and control buttons
- [ ] **POP-03**: Popover title bar has a provider dropdown (chevron) to switch providers without closing popover
- [ ] **POP-04**: Popover title bar has a refresh button (new session) and a copy-last-response button
- [ ] **POP-05**: Clicking character again, clicking outside popover, or pressing Escape closes the popover
- [ ] **POP-06**: Closing and reopening popover replays session history (chat is persistent within a session)
- [ ] **POP-07**: Popover input field accepts text; Enter sends message to active AI provider
- [ ] **POP-08**: Slash commands work in input: `/clear` (new session), `/copy` (copy last response), `/help` (show available commands)

### Streaming Terminal View

- [ ] **TERM-01**: AI response text streams word-by-word into the chat area as it is received
- [ ] **TERM-02**: User messages are displayed with styled prefix ("> " in accent color)
- [ ] **TERM-03**: Tool use events are displayed as two-line entries: tool name (accent) + summary (dim)
- [ ] **TERM-04**: Errors are displayed in red
- [ ] **TERM-05**: Chat area auto-scrolls to latest content during streaming
- [ ] **TERM-06**: "New session" marker line appears in chat when session is reset

### Thinking & Completion Bubbles

- [ ] **BUBBLE-01**: A speech bubble appears above the character showing a rotating thinking phrase while AI is processing and popover is closed
- [ ] **BUBBLE-02**: Thinking phrases rotate every 3-5 seconds (random) from a pool of 26 phrases
- [ ] **BUBBLE-03**: Phrase change is animated: 0.2s fade-out → swap text → 0.25s fade-in
- [ ] **BUBBLE-04**: On AI turn completion, bubble changes to a completion phrase ("done!", "all set!", etc.) and disappears after 3 seconds
- [ ] **BUBBLE-05**: Bubble styling is distinct for thinking vs completion states (different border/text colors per theme)
- [ ] **BUBBLE-06**: Bubble is hidden when popover is open; reappears appropriately on popover close

### Sound

- [ ] **SND-01**: A random completion sound plays from 9 bundled audio files when AI turn completes
- [ ] **SND-02**: Same sound is never played twice in a row
- [ ] **SND-03**: Sounds can be toggled on/off via tray menu; preference persists across restarts

### Themes

- [ ] **THEME-01**: Four visual themes available: Peach, Midnight, Cloud, Moss
- [ ] **THEME-02**: Each theme applies consistently to popover background, title bar, text colors, input field, separator, and bubble styling
- [ ] **THEME-03**: In Peach theme, each character's popover accent color matches its character color (Bruce green, Jazz orange)
- [ ] **THEME-04**: Active theme persists across restarts

### System Tray

- [ ] **TRAY-01**: App shows a system tray icon in the GNOME status area using AyatanaAppIndicator3 (with Gtk.StatusIcon fallback)
- [ ] **TRAY-02**: Tray menu has toggle checkboxes for Bruce and Jazz (show/hide each character)
- [ ] **TRAY-03**: Tray menu has a Provider submenu listing Claude and Gemini with availability indication
- [ ] **TRAY-04**: Tray menu has a Size submenu (Large / Medium / Small) with current size checked
- [ ] **TRAY-05**: Tray menu has a Style submenu (Peach / Midnight / Cloud / Moss) with current theme checked
- [ ] **TRAY-06**: Tray menu has a Sounds toggle (on/off with checkmark)
- [ ] **TRAY-07**: Tray menu has a Quit item that terminates all sessions and closes the app

### Settings Persistence

- [ ] **CFG-01**: App saves settings to `~/.config/lil-agents/config.json` on change
- [ ] **CFG-02**: Settings loaded on startup: provider, character size, theme, sounds enabled, character visibility
- [ ] **CFG-03**: First-run flag tracked in config to gate onboarding

### Onboarding

- [ ] **ONB-01**: On first run, a "hi!" bubble appears above Bruce after 2 seconds
- [ ] **ONB-02**: Clicking Bruce during onboarding opens a welcome popover with explanatory text (non-editable)
- [ ] **ONB-03**: Clicking outside the onboarding popover or pressing Escape dismisses it and marks onboarding complete

### Multi-display

- [ ] **DISP-01**: App detects which display has the taskbar and positions characters on that display
- [ ] **DISP-02**: Tray menu has a Display submenu allowing user to pin characters to a specific screen

---

## v2 Requirements

### Extended Providers

- **EXT-01**: OpenAI Codex CLI session support
- **EXT-02**: GitHub Copilot CLI session support
- **EXT-03**: Ollama / offline model session support (HTTP API to localhost:11434)

### Speech Input

- **SPEECH-01**: Microphone input via push-to-talk sends voice messages to active AI provider
- **SPEECH-02**: Transcription displayed in input field before sending (editable)

### Wayland Support

- **WAY-01**: App uses `gtk4-layer-shell` for Wayland layer protocol to position characters above taskbar
- **WAY-02**: App auto-detects X11 vs Wayland session and uses appropriate window management path

### Distribution

- **DIST-01**: App is packaged as a `.deb` file installable via `apt`
- **DIST-02**: App is available as an AppImage for distribution-agnostic install
- **DIST-03**: App checks for updates via a version endpoint and notifies user

---

## Out of Scope

| Feature | Reason |
|---------|--------|
| Windows / macOS builds | macOS original exists; this is a Linux port only |
| Per-character independent providers | Global provider only in v1; adds UI complexity |
| Settings GUI window | All settings in tray menu, same as macOS original |
| OpenClaw gateway | Network-based provider; not in scope for v1 |
| Debug overlay (red line) | Dev tool only; hidden behind `LAG_DEBUG=1` env var |
| Video-based character animation | HEVC transparent video unavailable on Linux; sprite sheets used instead |

---

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| WIN-01 | Phase 1 | Pending |
| WIN-02 | Phase 1 | Pending |
| WIN-03 | Phase 1 | Pending |
| WIN-04 | Phase 1 | Pending |
| WIN-05 | Phase 1 | Pending |
| ANIM-01 | Phase 2 | Pending |
| ANIM-02 | Phase 2 | Pending |
| ANIM-03 | Phase 2 | Pending |
| ANIM-04 | Phase 2 | Pending |
| ANIM-05 | Phase 2 | Pending |
| ANIM-06 | Phase 2 | Pending |
| ANIM-07 | Phase 2 | Pending |
| ANIM-08 | Phase 2 | Pending |
| CLAUDE-01 | Phase 3 | Pending |
| CLAUDE-02 | Phase 3 | Pending |
| CLAUDE-03 | Phase 3 | Pending |
| CLAUDE-04 | Phase 3 | Pending |
| CLAUDE-05 | Phase 3 | Pending |
| CLAUDE-06 | Phase 3 | Pending |
| CLAUDE-07 | Phase 3 | Pending |
| CLAUDE-08 | Phase 3 | Pending |
| CLAUDE-09 | Phase 3 | Pending |
| GEM-01 | Phase 3 | Pending |
| GEM-02 | Phase 3 | Pending |
| GEM-03 | Phase 3 | Pending |
| GEM-04 | Phase 3 | Pending |
| GEM-05 | Phase 3 | Pending |
| PROV-01 | Phase 3 | Pending |
| PROV-02 | Phase 3 | Pending |
| PROV-03 | Phase 3 | Pending |
| PROV-04 | Phase 3 | Pending |
| POP-01 | Phase 4 | Pending |
| POP-02 | Phase 4 | Pending |
| POP-03 | Phase 4 | Pending |
| POP-04 | Phase 4 | Pending |
| POP-05 | Phase 4 | Pending |
| POP-06 | Phase 4 | Pending |
| POP-07 | Phase 4 | Pending |
| POP-08 | Phase 4 | Pending |
| TERM-01 | Phase 4 | Pending |
| TERM-02 | Phase 4 | Pending |
| TERM-03 | Phase 4 | Pending |
| TERM-04 | Phase 4 | Pending |
| TERM-05 | Phase 4 | Pending |
| TERM-06 | Phase 4 | Pending |
| THEME-01 | Phase 4 | Pending |
| THEME-02 | Phase 4 | Pending |
| THEME-03 | Phase 4 | Pending |
| THEME-04 | Phase 4 | Pending |
| BUBBLE-01 | Phase 5 | Pending |
| BUBBLE-02 | Phase 5 | Pending |
| BUBBLE-03 | Phase 5 | Pending |
| BUBBLE-04 | Phase 5 | Pending |
| BUBBLE-05 | Phase 5 | Pending |
| BUBBLE-06 | Phase 5 | Pending |
| SND-01 | Phase 5 | Pending |
| SND-02 | Phase 5 | Pending |
| SND-03 | Phase 5 | Pending |
| TRAY-01 | Phase 6 | Pending |
| TRAY-02 | Phase 6 | Pending |
| TRAY-03 | Phase 6 | Pending |
| TRAY-04 | Phase 6 | Pending |
| TRAY-05 | Phase 6 | Pending |
| TRAY-06 | Phase 6 | Pending |
| TRAY-07 | Phase 6 | Pending |
| CFG-01 | Phase 6 | Pending |
| CFG-02 | Phase 6 | Pending |
| CFG-03 | Phase 6 | Pending |
| ONB-01 | Phase 6 | Pending |
| ONB-02 | Phase 6 | Pending |
| ONB-03 | Phase 6 | Pending |
| DISP-01 | Phase 6 | Pending |
| DISP-02 | Phase 6 | Pending |

**Coverage:**
- v1 requirements: 73 total
- Mapped to phases: 73
- Unmapped: 0

---
*Requirements defined: 2026-04-13*
*Last updated: 2026-04-13 — traceability populated after roadmap creation*
