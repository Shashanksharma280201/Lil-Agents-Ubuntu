"""
gemini_session.py — Gemini CLI per-turn subprocess session.

Unlike Claude (which keeps a single long-lived process), the Gemini CLI
is designed to be invoked once per turn. Each call to send() spawns a fresh
subprocess. --resume latest is added on the second and subsequent turns
so Gemini picks up the conversation history from its own local store.

Output parsing handles both JSONL format (newer Gemini CLI) and plain-text
(older / stripped-down installs). stderr spinner noise is filtered so only
real errors reach the on_error callback.

Thread model:
  - Each subprocess's stdout and stderr are read in daemon threads.
  - All callbacks dispatched to GTK main thread via GLib.idle_add().

Requirements covered: GEM-01, GEM-02, GEM-03, GEM-04, GEM-05,
                       PROV-01, PROV-02, PROV-03, PROV-04
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
from typing import List, Optional

import gi
gi.require_version("GLib", "2.0")
from gi.repository import GLib

from .agent_session import AgentMessage, AgentProvider, AgentSession, MessageRole
from .shell_env import build_clean_env, find_binary


# Gemini CLI stderr progress indicator prefixes to suppress (GEM-04)
_SPINNER_CHARS = frozenset("✓→◆⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏")


def _is_noise(line: str) -> bool:
    """Return True if a Gemini stderr line is a progress indicator to suppress."""
    stripped = line.strip()
    if not stripped:
        return True
    # Unicode spinner / progress symbols
    first_char = stripped[0]
    if first_char in _SPINNER_CHARS:
        return True
    # Keyring initialisation errors common in headless / CI environments
    if "Keychain initialization" in stripped:
        return True
    return False


class GeminiSession(AgentSession):
    """
    Per-turn Gemini CLI session.

    start()   → Resolves binary path; fires on_session_ready. No process yet.
    send(msg) → Spawns `gemini --yolo [-p msg]` (first turn) or
                `gemini --yolo --resume latest -p msg` (subsequent turns).
    terminate() → Kills the current in-flight subprocess if any.

    History is accumulated in memory; Gemini maintains its own disk-based
    history via --resume latest, so conversation context is preserved across
    turns without us having to manage it.
    """

    def __init__(self) -> None:
        # --- Callbacks ---
        self.on_text:           Optional[callable] = None
        self.on_error:          Optional[callable] = None
        self.on_tool_use:       Optional[callable] = None
        self.on_tool_result:    Optional[callable] = None
        self.on_session_ready:  Optional[callable] = None
        self.on_turn_complete:  Optional[callable] = None
        self.on_process_exit:   Optional[callable] = None

        # --- State ---
        self._proc:            Optional[subprocess.Popen] = None
        self._is_running:      bool                       = False
        self._is_busy:         bool                       = False
        self._is_first_turn:   bool                       = True
        self._binary_path:     Optional[str]              = None

        # --- Per-turn parser state ---
        self._line_buffer:     str                        = ""
        self._current_text:    str                        = ""
        self._got_json:        bool                       = False  # JSONL detected

        # --- Session history ---
        self._history:         List[AgentMessage]         = []

    # ------------------------------------------------------------------
    # AgentSession properties
    # ------------------------------------------------------------------

    @property
    def is_running(self) -> bool:
        return self._is_running

    @property
    def is_busy(self) -> bool:
        return self._is_busy

    @property
    def history(self) -> List[AgentMessage]:
        return self._history

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Locate gemini binary (GEM-02) and signal ready. No process spawned yet."""
        if self._binary_path is not None:
            self._is_running = True
            if self.on_session_ready:
                GLib.idle_add(self.on_session_ready)
            return

        path = find_binary("gemini")
        if path is None:
            msg = f"Gemini CLI not found.\n\n{AgentProvider.GEMINI.install_instructions}"
            self._history.append(AgentMessage(MessageRole.ERROR, msg))
            if self.on_error:
                GLib.idle_add(self.on_error, msg)
            return

        self._binary_path = path
        self._is_running  = True
        if self.on_session_ready:
            GLib.idle_add(self.on_session_ready)

    def send(self, message: str) -> None:
        """Spawn a new Gemini subprocess for this turn (GEM-01)."""
        if not self._is_running or self._binary_path is None:
            return

        self._is_busy       = True
        self._current_text  = ""
        self._line_buffer   = ""
        self._got_json      = False
        self._history.append(AgentMessage(MessageRole.USER, message))

        # Build args — GEM-01
        if self._is_first_turn:
            args = [self._binary_path, "--yolo", "-p", message]
        else:
            args = [self._binary_path, "--yolo", "--resume", "latest", "-p", message]

        # Extra npm/local bin paths gemini is commonly installed to
        env = build_clean_env(extra_paths=[
            os.path.expanduser("~/.npm-global/bin"),
            os.path.expanduser("~/.local/bin"),
        ])

        try:
            proc = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                close_fds=True,
            )
        except Exception as exc:
            self._is_busy = False
            msg = f"Failed to launch Gemini CLI: {exc}"
            self._history.append(AgentMessage(MessageRole.ERROR, msg))
            if self.on_error:
                GLib.idle_add(self.on_error, msg)
            return

        self._proc         = proc
        self._is_first_turn = False

        # Start reader threads
        t = threading.Thread(
            target=self._reader_loop, args=(proc,), daemon=True
        )
        t.start()

    def terminate(self) -> None:
        """Kill the current in-flight subprocess (PROV-03)."""
        self._is_running = False
        self._is_busy    = False
        if self._proc is not None:
            try:
                self._proc.terminate()
            except ProcessLookupError:
                pass
            self._proc = None

    # ------------------------------------------------------------------
    # Reader thread
    # ------------------------------------------------------------------

    def _reader_loop(self, proc: subprocess.Popen) -> None:
        """
        Reads stdout line-by-line and stderr in a secondary daemon thread.
        Dispatches to GTK main thread when done.
        """
        collected_text = ""

        # Stderr reader sub-thread (GEM-04: filter noise)
        def _read_stderr() -> None:
            assert proc.stderr is not None
            for raw in proc.stderr:
                line = raw.decode("utf-8", errors="replace").rstrip()
                if not _is_noise(line):
                    GLib.idle_add(self._emit_error, line)

        stderr_t = threading.Thread(target=_read_stderr, daemon=True)
        stderr_t.start()

        # Stdout reader (main thread of _reader_loop)
        assert proc.stdout is not None
        for raw in proc.stdout:
            text = raw.decode("utf-8", errors="replace")
            collected_text += text
            GLib.idle_add(self._process_chunk, text)

        proc.wait()
        stderr_t.join(timeout=1.0)

        # Dispatch completion to GTK thread (GEM-05)
        GLib.idle_add(self._on_complete, collected_text)

    # ------------------------------------------------------------------
    # Turn completion (GTK main thread)
    # ------------------------------------------------------------------

    def _on_complete(self, collected_text: str) -> None:
        """
        Called on the GTK main thread after the subprocess exits (GEM-05).
        Flushes any remaining buffer, saves history, fires on_turn_complete.
        """
        # Flush any partial line left in buffer
        if self._line_buffer.strip():
            self._parse_line(self._line_buffer.strip())
            self._line_buffer = ""

        # If we never saw JSON, treat all collected output as plain text (GEM-03)
        if not self._got_json and self._is_busy:
            text = collected_text.strip()
            if text and not self._current_text:
                self._current_text = text
                if self.on_text:
                    self.on_text(text)

        # Persist final assistant message if not already saved
        if self._current_text and (
            not self._history or self._history[-1].role != MessageRole.ASSISTANT
        ):
            self._history.append(AgentMessage(MessageRole.ASSISTANT, self._current_text))

        if self._is_busy:
            self._is_busy = False
            if self.on_turn_complete:
                self.on_turn_complete()

    # ------------------------------------------------------------------
    # JSONL / plain-text parsing (GTK main thread via idle_add)
    # ------------------------------------------------------------------

    def _emit_error(self, msg: str) -> None:
        if self.on_error:
            self.on_error(msg)

    def _process_chunk(self, text: str) -> None:
        self._line_buffer += text
        while "\n" in self._line_buffer:
            line, self._line_buffer = self._line_buffer.split("\n", 1)
            line = line.strip()
            if line:
                self._parse_line(line)

    def _parse_line(self, line: str) -> None:
        """Try JSONL; fall back to plain streaming text (GEM-03)."""
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            # Plain-text fallback — only stream if we haven't seen JSON yet
            if not self._got_json:
                chunk = line + "\n"
                self._current_text += chunk
                if self.on_text:
                    self.on_text(chunk)
            return

        self._got_json = True
        self._handle_json_event(obj)

    def _handle_json_event(self, obj: dict) -> None:
        """Dispatch a parsed JSONL event object."""
        event_type = obj.get("type") or obj.get("event") or ""
        data = obj.get("data", obj)

        # ---- text / content ----
        if event_type in ("content", "text", "delta", "message"):
            text = (
                data.get("text") or data.get("content")
                or obj.get("text") or ""
            )
            # Handle role+content dict
            if not text and obj.get("role") == "assistant":
                text = obj.get("content") or ""
            if text:
                self._current_text += text
                if self.on_text:
                    self.on_text(text)

        # ---- tool use ----
        elif event_type in ("tool_call", "function_call", "tool_use"):
            tool_name = data.get("name") or obj.get("tool_name") or "Tool"
            if tool_name == "activate_skill":
                return  # internal Gemini noise
            input_ = (
                data.get("input") or data.get("arguments")
                or obj.get("parameters") or {}
            )
            summary = _gem_tool_summary(tool_name, input_)
            self._history.append(
                AgentMessage(MessageRole.TOOL_USE, f"{tool_name}: {summary}")
            )
            if self.on_tool_use:
                self.on_tool_use(tool_name, input_)

        # ---- tool result ----
        elif event_type in ("tool_result", "function_result"):
            output   = data.get("output") or data.get("result") or ""
            is_error = data.get("is_error", False) or (obj.get("status") == "error")
            summary  = str(output)[:80]
            self._history.append(AgentMessage(
                MessageRole.TOOL_RESULT,
                f"ERROR: {summary}" if is_error else summary,
            ))
            if self.on_tool_result:
                self.on_tool_result(summary, is_error)

        # ---- done / end / result ----
        elif event_type in ("done", "end", "complete", "turn_end", "result"):
            if self._is_busy:
                self._is_busy = False
                result = obj.get("result") or data.get("text") or ""
                if result:
                    self._history.append(AgentMessage(MessageRole.ASSISTANT, result))
                elif self._current_text:
                    self._history.append(
                        AgentMessage(MessageRole.ASSISTANT, self._current_text)
                    )
                if self.on_turn_complete:
                    self.on_turn_complete()

        # ---- error ----
        elif event_type == "error":
            msg = data.get("message") or data.get("error") or "Unknown Gemini error"
            self._history.append(AgentMessage(MessageRole.ERROR, msg))
            if self.on_error:
                self.on_error(msg)

        # ---- unknown — try to surface any text ----
        else:
            text = obj.get("text") or obj.get("content") or ""
            if text:
                self._current_text += text
                if self.on_text:
                    self.on_text(text)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _gem_tool_summary(tool_name: str, params: dict) -> str:
    key_map = {
        "run_shell_command": "command",
        "read_file":         "file_path",
        "replace":           "file_path",
        "write_file":        "file_path",
        "glob":              "pattern",
        "grep_search":       "pattern",
    }
    key = key_map.get(tool_name)
    if key and key in params:
        return str(params[key])
    return ", ".join(list(params.keys())[:3])
