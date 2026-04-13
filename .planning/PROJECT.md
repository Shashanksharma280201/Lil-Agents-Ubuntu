# lil-agents Linux

## What This Is

A Linux/Ubuntu port of lil-agents — two animated AI companion characters (Bruce and Jazz) that walk above the GNOME taskbar. Click a character to open a compact terminal-style chat powered by Claude Code or Gemini CLI, with full agentic system access: the assistant can read files, open folders (GUI and terminal), run commands (with user permission), and perform real tasks on the system. Essentially Claude Code with an animated GUI personality living on your desktop.

## Core Value

Characters are always visible on the desktop, one click away from a fully agentic AI assistant that can do real work on the system — the same experience as the macOS original, built natively for Ubuntu/GNOME on X11.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] Two animated characters walk above the GNOME taskbar continuously
- [ ] Characters rendered with sprite-sheet animation that visually matches the macOS originals as closely as possible
- [ ] Transparent, frameless, always-on-top windows at taskbar level (X11)
- [ ] Click character → opens compact popover terminal (420×310px, same as macOS)
- [ ] Claude CLI session: full agentic mode with system access (read files, run commands, open folders)
- [ ] Gemini CLI session support
- [ ] Permission prompt shown in chat before any command/file-write/destructive action executes
- [ ] Session persists within a popover; user can start new session via refresh button
- [ ] Thinking bubble appears above character while AI is processing
- [ ] Completion sound plays when AI turn finishes
- [ ] Completion bubble ("done!", "all set!", etc.) appears briefly above character
- [ ] System tray / menubar icon with menu: toggle characters, switch provider, switch size, switch theme, toggle sounds
- [ ] Four visual themes: Peach, Midnight, Cloud, Moss
- [ ] Three character sizes: Large, Medium, Small
- [ ] Slash commands in chat: /clear, /copy, /help
- [ ] Copy last response button in popover title bar
- [ ] Refresh session button in popover title bar
- [ ] Provider switcher dropdown inside popover title bar
- [ ] Settings persist across restarts (provider, size, theme, sounds) via config file

### Out of Scope

- Speech-to-text input — deferred to future milestone
- Wayland support — X11 only for v1 (Ubuntu 22.04 LTS runs X11 by default)
- Additional providers (Codex, Copilot, OpenCode, OpenClaw) — v2
- Auto-update (Sparkle equivalent) — v2
- Offline model support (Ollama) — v2
- Packaging / .deb / AppImage — v2
- Windows / macOS support — not in scope

## Context

- **Reference implementation**: macOS Swift/AppKit app at `/tmp/lil-agents` — full source available for porting logic
- **Target system**: Ubuntu 22.04 LTS, GNOME, X11 session (confirmed `$XDG_SESSION_TYPE=x11`)
- **Available tools**: Python 3.10, PyGObject (GTK3), pygame 2.6.1, Pillow — all already installed
- **Claude CLI**: `/usr/bin/claude` v2.0.14 (Claude Code) — no separate API key needed
- **Display**: X11 with compositing enabled, RGBA visual confirmed — transparency works
- **Character animation**: HEVC transparent video not available on Linux; will use sprite sheet animation via pygame/Cairo rendered into GTK DrawingArea
- **Primary user**: Developer's personal use first, then open release for Ubuntu community
- **Agentic mode**: Claude runs with `--dangerously-skip-permissions` equivalent but surfaces permission prompts in the chat UI for destructive/sensitive actions

## Constraints

- **Tech Stack**: Python 3 + GTK3 (PyGObject) + pygame — no new heavy dependencies; everything already installed on target system
- **Display**: X11 only — `GDK_WINDOW_TYPE_HINT_DOCK` + `stick()` + `keep_above()` for always-on-top transparent windows
- **Feature parity**: Match macOS original behavior exactly for v1; no new features until parity is achieved
- **No API costs**: All AI runs through locally installed CLIs (claude, gemini) — no cloud API keys in the app
- **Working directory**: Starts from home directory (`~`), same as macOS original

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python + GTK3 + pygame | All pre-installed on Ubuntu 22.04, no dependency install needed, GTK3 has proven compositing/transparency on X11 | — Pending |
| X11-only for v1 | Ubuntu 22.04 defaults to X11; Wayland layer-shell adds complexity; can add later | — Pending |
| Sprite sheet animation | HEVC transparent video unavailable on Linux; sprite sheets render via Cairo into GTK DrawingArea at 60fps via GLib timer | — Pending |
| Claude + Gemini for v1 | User's primary tools; other providers deferred to keep v1 scope tight | — Pending |
| Feature parity first | Match macOS exactly before adding Linux-specific features (speech-to-text, etc.) | — Pending |

---
*Last updated: 2026-04-13 after initialization*
