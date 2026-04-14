# Roadmap: lil-agents Linux

## Overview

Build a Linux/Ubuntu port of lil-agents in six dependency-ordered phases. The sequence is dictated by hard technical dependencies: transparent window infrastructure must exist before characters can be drawn; animation must run before the AI layer is built on top of it; the AI session layer must be validated in isolation before streaming UI consumes it; bubbles and sound depend on session lifecycle events from Phase 3; and the tray/settings layer configures all prior components and is cleanest to wire up last. Each phase completes one coherent, independently verifiable capability.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: Window Infrastructure** - Transparent, frameless, always-on-top GTK windows positioned above the GNOME taskbar
- [ ] **Phase 2: Sprite Animation** - Bruce and Jazz walk continuously above the taskbar using sprite-sheet animation
- [ ] **Phase 3: AI Session Layer** - Claude and Gemini CLI sessions stream responses via background threads to the GTK main thread
- [ ] **Phase 4: Popover and Streaming UI** - Clicking a character opens a themed 420x310 terminal-style chat that streams AI responses
- [ ] **Phase 5: Personality Layer** - Thinking and completion speech bubbles appear above characters; completion sound plays
- [ ] **Phase 6: System Tray, Settings, and Polish** - System tray menu, persistent config, onboarding, and multi-display support complete the app

## Phase Details

### Phase 1: Window Infrastructure
**Goal**: Transparent, frameless, always-on-top GTK windows are positioned correctly above the GNOME taskbar and remain visible across workspaces
**Depends on**: Nothing (first phase)
**Requirements**: WIN-01, WIN-02, WIN-03, WIN-04, WIN-05
**Success Criteria** (what must be TRUE):
  1. Running the app produces two visible windows sitting flush above the GNOME taskbar — no taskbar entry, no title bar, no window switcher entry
  2. Windows are transparent: clicking in a transparent area of a window passes through to whatever is beneath it
  3. Windows remain on top of all other application windows and stay visible when switching to any virtual desktop
  4. On a system without a compositor, the app starts without crashing and shows a degraded-mode indication rather than silently breaking
  5. Taskbar geometry is correctly detected so windows are positioned at the right Y coordinate even if the taskbar height changes
**Plans**: 2 plans

Plans:
- [ ] 01-01-PLAN.md — Project scaffold + config.py + shell_env.py + taskbar_geometry.py
- [ ] 01-02-PLAN.md — Transparent character window (GTK3 RGBA + DOCK hint + Cairo + per-pixel hit-test)

### Phase 2: Sprite Animation
**Goal**: Bruce and Jazz animate continuously above the taskbar — walking, pausing, reversing direction, and respecting each other's space
**Depends on**: Phase 1
**Requirements**: ANIM-01, ANIM-02, ANIM-03, ANIM-04, ANIM-05, ANIM-06, ANIM-07, ANIM-08
**Success Criteria** (what must be TRUE):
  1. Bruce (green-tinted) and Jazz (orange-tinted) walk back and forth above the taskbar continuously without freezing or tearing
  2. Characters flip to face their direction of travel and pause between walks for 5–12 seconds before resuming
  3. Walk motion uses smooth easing (accelerate, cruise, decelerate) that visually matches the macOS original timing
  4. The two characters never overlap — they maintain at least 0.12 position units of separation at all times
  5. Changing character size via config produces visibly different Large/Medium/Small sprites with animation remaining smooth at all three sizes
**Plans**: TBD

### Phase 3: AI Session Layer
**Goal**: Claude and Gemini CLI subprocesses launch reliably from a GUI context, stream output safely to the GTK main thread, and signal turn completion
**Depends on**: Phase 2
**Requirements**: CLAUDE-01, CLAUDE-02, CLAUDE-03, CLAUDE-04, CLAUDE-05, CLAUDE-06, CLAUDE-07, CLAUDE-08, CLAUDE-09, GEM-01, GEM-02, GEM-03, GEM-04, GEM-05, PROV-01, PROV-02, PROV-03, PROV-04
**Success Criteria** (what must be TRUE):
  1. Sending a message to Claude produces a streamed NDJSON response with tool-use events visible — no silent hang due to block-buffered stdout
  2. Sending a message to Gemini produces a complete response in both JSONL and plain-text output modes
  3. Launching the app from a `.desktop` file (not a terminal) still finds `claude` and `gemini` in the user's PATH
  4. When a provider binary is not found, the chat area shows human-readable install instructions instead of an error traceback
  5. Switching provider terminates the current session cleanly — no orphan subprocess remains after switching
**Plans**: TBD

### Phase 4: Popover and Streaming UI
**Goal**: Clicking a character opens a fully functional themed chat window that streams AI responses in real time, with provider switching, session controls, and slash commands
**Depends on**: Phase 3
**Requirements**: POP-01, POP-02, POP-03, POP-04, POP-05, POP-06, POP-07, POP-08, TERM-01, TERM-02, TERM-03, TERM-04, TERM-05, TERM-06, THEME-01, THEME-02, THEME-03, THEME-04
**Success Criteria** (what must be TRUE):
  1. Clicking Bruce or Jazz opens a 420x310 themed popover above that character; clicking again, clicking outside, or pressing Escape closes it
  2. AI response text streams word-by-word into the chat area as it arrives; the view auto-scrolls to the latest line during streaming
  3. Tool use events appear as styled two-line entries; errors appear in red; user messages appear with the "> " accent prefix
  4. The provider dropdown, refresh button, and copy button in the title bar all function; slash commands /clear, /copy, /help all work in the input field
  5. Closing and reopening the popover replays the full session history — the conversation is not lost
  6. Switching theme via config changes the popover background, title bar, text colors, and input field consistently across all four themes (Peach, Midnight, Cloud, Moss)
**Plans**: TBD

### Phase 5: Personality Layer
**Goal**: Speech bubbles appear above characters during AI processing and on completion; a sound plays when the AI finishes its turn
**Depends on**: Phase 3
**Requirements**: BUBBLE-01, BUBBLE-02, BUBBLE-03, BUBBLE-04, BUBBLE-05, BUBBLE-06, SND-01, SND-02, SND-03
**Success Criteria** (what must be TRUE):
  1. While the AI is processing with the popover closed, a thinking bubble appears above the active character showing a rotating phrase that changes every 3–5 seconds with a visible fade transition
  2. When the AI turn completes, the bubble switches to a completion phrase ("done!", "all set!", etc.) and disappears after 3 seconds
  3. Bubble styling visually differs between thinking and completion states (distinct border and text colors)
  4. The bubble is hidden while the popover is open and reappears appropriately after the popover closes if a session is still active
  5. A completion sound plays from the bundled audio files on every AI turn finish; the same sound is never played twice in a row; sounds can be toggled off
**Plans**: TBD

### Phase 6: System Tray, Settings, and Polish
**Goal**: A system tray icon provides full control over the app; all settings persist across restarts; first-run onboarding introduces new users; multi-display positioning works correctly
**Depends on**: Phase 4, Phase 5
**Requirements**: TRAY-01, TRAY-02, TRAY-03, TRAY-04, TRAY-05, TRAY-06, TRAY-07, CFG-01, CFG-02, CFG-03, ONB-01, ONB-02, ONB-03, DISP-01, DISP-02
**Success Criteria** (what must be TRUE):
  1. A tray icon appears in the GNOME status area; its menu contains working toggles for Bruce/Jazz visibility, provider, size, theme, sounds, and quit
  2. Changing provider, size, theme, or sound toggle via the tray menu takes effect immediately and persists after restarting the app
  3. On first run only, a "hi!" bubble appears above Bruce and clicking Bruce opens a welcome popover; dismissing it marks onboarding complete and it never appears again
  4. On a multi-monitor setup, characters appear on the display that has the taskbar; the tray menu Display submenu allows pinning characters to a specific screen
**Plans**: TBD

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Window Infrastructure | 0/2 | Planned | - |
| 2. Sprite Animation | 0/TBD | Not started | - |
| 3. AI Session Layer | 0/TBD | Not started | - |
| 4. Popover and Streaming UI | 0/TBD | Not started | - |
| 5. Personality Layer | 0/TBD | Not started | - |
| 6. System Tray, Settings, and Polish | 0/TBD | Not started | - |
