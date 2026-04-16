"""
claude_session.py — Claude CLI long-lived subprocess session.

Implements the NDJSON streaming protocol used by `claude --output-format
stream-json --input-format stream-json`. Contrary to what CLAUDE-03 assumed,
the Linux build of Claude CLI (Node.js) does NOT block-buffer line-by-line
output when stdout is a PIPE in stream-json mode — each NDJSON line arrives
as soon as it is emitted. Therefore we use a plain subprocess.PIPE for both
stdin and stdout (simpler and more reliable than a PTY on Linux).

PTY note: The `pty` module approach was investigated and caused Ink to enter
interactive mode (showing the API key prompt UI before NDJSON mode started).
Regular Pipe is the correct choice.

ANTHROPIC_API_KEY stripping: When ANTHROPIC_API_KEY is present in the env,
Claude CLI shows an interactive "use this key?" prompt before entering stream-
json mode, hanging the session. We strip it from the subprocess env so Claude
uses its OAuth token (the account the user is logged in with). If the user
explicitly wants API-key auth, they should configure it in Claude CLI directly
(claude config set apiKey ...).

Thread model:
  - proc.stdout is read line-by-line in a daemon background thread.
  - All callbacks dispatched to the GTK main thread via GLib.idle_add().

Requirements covered: CLAUDE-01, CLAUDE-02, CLAUDE-03*, CLAUDE-04,
                       CLAUDE-05, CLAUDE-06, CLAUDE-07, CLAUDE-08, CLAUDE-09
  * PTY replaced by verified no-buffer-issue on Linux stream-json mode.
"""

from __future__ import annotations

import json
import subprocess
import threading
from typing import List, Optional

import gi
gi.require_version("GLib", "2.0")
from gi.repository import GLib

from .agent_session import AgentMessage, AgentProvider, AgentSession, MessageRole
from .shell_env import build_clean_env, find_binary

# Additional env vars to strip to prevent interactive prompts / nested sessions
_STRIP_EXTRA = {
    "ANTHROPIC_API_KEY",    # triggers interactive "use this key?" prompt in CLI
    "ANTHROPIC_BASE_URL",   # redirect would confuse the session
    "ANTHROPIC_AUTH_TOKEN", # alternative auth var
}


class ClaudeSession(AgentSession):
    """
    Long-lived `claude` CLI subprocess session.

    The process stays alive between turns (unlike Gemini which spawns a new
    subprocess per message). Messages are sent as NDJSON lines to stdin;
    streamed NDJSON lines are read from stdout in a background thread.

    Lifecycle:
      start()     → resolves binary, spawns process, background reader starts.
                    on_session_ready fires when system/init arrives.
      send(msg)   → writes NDJSON user message to stdin. Queues if not yet started.
      terminate() → kills process, no further callbacks.
    """

    def __init__(self) -> None:
        # --- Callbacks (set by consumer) ---
        self.on_text:           Optional[callable] = None
        self.on_error:          Optional[callable] = None
        self.on_tool_use:       Optional[callable] = None
        self.on_tool_result:    Optional[callable] = None
        self.on_session_ready:  Optional[callable] = None
        self.on_turn_complete:  Optional[callable] = None
        self.on_process_exit:   Optional[callable] = None

        # --- Subprocess state ---
        self._proc:         Optional[subprocess.Popen] = None
        self._is_running:   bool                       = False
        self._is_busy:      bool                       = False

        # --- Message queue for pre-start sends ---
        self._pending:      List[str]                  = []

        # --- Per-turn parser state ---
        self._line_buffer:  str                        = ""
        self._current_text: str                        = ""

        # --- Session history (CLAUDE-09) ---
        self._history:      List[AgentMessage]         = []

        # --- Cached binary path ---
        self._binary_path:  Optional[str]              = None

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
        """Locate claude binary (CLAUDE-02) and spawn the subprocess."""
        if self._binary_path:
            self._launch(self._binary_path)
            return

        path = find_binary("claude")
        if path is None:
            msg = f"Claude CLI not found.\n\n{AgentProvider.CLAUDE.install_instructions}"
            self._history.append(AgentMessage(MessageRole.ERROR, msg))
            GLib.idle_add(self._emit_error, msg)
            return

        self._binary_path = path
        self._launch(path)

    def send(self, message: str) -> None:
        """Queue or immediately send a user message."""
        if not self._is_running or self._proc is None:
            self._pending.append(message)
            if not self._is_running:
                self.start()
            return
        self._write_message(message)

    def terminate(self) -> None:
        """Kill the subprocess and release resources."""
        self._is_running = False
        self._is_busy    = False
        self._pending.clear()

        if self._proc is not None:
            try:
                self._proc.terminate()
            except ProcessLookupError:
                pass
            self._proc = None

    # ------------------------------------------------------------------
    # Subprocess launch (CLAUDE-01, CLAUDE-04)
    # ------------------------------------------------------------------

    def _launch(self, binary_path: str) -> None:
        """Spawn `claude` with stream-json I/O (CLAUDE-01, CLAUDE-04)."""
        env = build_clean_env()

        # Strip additional vars that trigger interactive prompts or nest sessions
        for key in _STRIP_EXTRA:
            env.pop(key, None)

        try:
            proc = subprocess.Popen(
                [
                    binary_path,
                    "--output-format", "stream-json",   # CLAUDE-01
                    "--input-format",  "stream-json",
                    "--verbose",
                    "--dangerously-skip-permissions",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                close_fds=True,
            )
        except Exception as exc:
            msg = (
                f"Failed to launch Claude CLI: {exc}\n\n"
                f"{AgentProvider.CLAUDE.install_instructions}"
            )
            self._history.append(AgentMessage(MessageRole.ERROR, msg))
            GLib.idle_add(self._emit_error, msg)
            return

        self._proc      = proc
        self._is_running = True
        self._line_buffer = ""
        self._current_text = ""

        # Launch background stdout reader
        t = threading.Thread(target=self._reader_loop, args=(proc,), daemon=True)
        t.start()

        # Signal ready immediately — Claude CLI does NOT emit system/init
        # until it receives the first message, so consumers shouldn't gate
        # their send() on on_session_ready. We fire it now so that Phase 4
        # UI can enable the input field as soon as the process is live.
        if self.on_session_ready:
            GLib.idle_add(self.on_session_ready)

        # Drain any messages queued before start() completed
        for msg in self._pending:
            self._write_message(msg)
        self._pending.clear()

    # ------------------------------------------------------------------
    # Message writing
    # ------------------------------------------------------------------

    def _write_message(self, message: str) -> None:
        """Encode and write a user message as NDJSON to claude's stdin."""
        self._is_busy = True
        self._current_text = ""
        self._history.append(AgentMessage(MessageRole.USER, message))

        payload = json.dumps({
            "type": "user",
            "message": {"role": "user", "content": message},
        })
        try:
            assert self._proc is not None
            self._proc.stdin.write((payload + "\n").encode())
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError):
            pass  # process may have exited; termination handler cleans up

    # ------------------------------------------------------------------
    # Background reader thread
    # ------------------------------------------------------------------

    def _reader_loop(self, proc: subprocess.Popen) -> None:
        """
        Reads stdout line-by-line and dispatches each line to the GTK main
        thread via GLib.idle_add. stderr is drained silently.
        """
        def _drain_stderr() -> None:
            assert proc.stderr is not None
            for raw in proc.stderr:
                pass  # swallow; Claude emits no meaningful stderr in stream-json

        stderr_t = threading.Thread(target=_drain_stderr, daemon=True)
        stderr_t.start()

        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.decode("utf-8", errors="replace").rstrip()
            if line:
                GLib.idle_add(self._parse_line, line)

        proc.wait()
        stderr_t.join(timeout=1.0)
        GLib.idle_add(self._on_reader_done)

    def _on_reader_done(self) -> None:
        """Called on GTK main thread when reader loop exits."""
        self._is_running = False
        self._is_busy    = False
        if self.on_process_exit:
            self.on_process_exit()

    # ------------------------------------------------------------------
    # NDJSON parsing — on GTK main thread via idle_add (CLAUDE-05–08)
    # ------------------------------------------------------------------

    def _parse_line(self, line: str) -> None:
        """Parse one complete NDJSON line."""
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return

        msg_type = obj.get("type", "")

        # system/init — session confirmed (CLAUDE-05).
        # on_session_ready was already fired at process launch; no second fire.
        if msg_type == "system":
            pass  # init handled; future subtype values may be added here

        # assistant → text + tool_use blocks (CLAUDE-05, CLAUDE-06)
        elif msg_type == "assistant":
            message = obj.get("message", {})
            for block in message.get("content", []):
                block_type = block.get("type", "")
                if block_type == "text":
                    text = block.get("text", "")
                    self._current_text += text
                    if self.on_text:
                        self.on_text(text)
                elif block_type == "tool_use":
                    tool_name  = block.get("name", "Tool")
                    tool_input = block.get("input", {})
                    summary    = _tool_summary(tool_name, tool_input)
                    entry      = f"{tool_name}: {summary}"
                    self._history.append(AgentMessage(MessageRole.TOOL_USE, entry))
                    if self.on_tool_use:
                        self.on_tool_use(tool_name, tool_input)   # CLAUDE-06

        # user → tool_result blocks (CLAUDE-07)
        elif msg_type == "user":
            message = obj.get("message", {})
            for block in message.get("content", []):
                if block.get("type") != "tool_result":
                    continue
                is_error = block.get("is_error", False)
                summary  = _extract_tool_result_summary(obj, block)
                self._history.append(AgentMessage(
                    MessageRole.TOOL_RESULT,
                    f"ERROR: {summary}" if is_error else summary,
                ))
                if self.on_tool_result:
                    self.on_tool_result(summary, is_error)   # CLAUDE-07

        # result → turn complete (CLAUDE-08, CLAUDE-09)
        elif msg_type == "result":
            self._is_busy = False
            final = obj.get("result") or self._current_text
            if final:
                self._history.append(AgentMessage(MessageRole.ASSISTANT, final))
            self._current_text = ""
            if self.on_turn_complete:
                self.on_turn_complete()   # CLAUDE-08

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _emit_error(self, msg: str) -> None:
        if self.on_error:
            self.on_error(msg)


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _tool_summary(tool_name: str, input_: dict) -> str:
    """Return a one-line human summary of a tool_use block."""
    key_map = {
        "Bash":  "command",
        "Read":  "file_path",
        "Edit":  "file_path",
        "Write": "file_path",
        "Glob":  "pattern",
        "Grep":  "pattern",
    }
    key = key_map.get(tool_name)
    if key and key in input_:
        return str(input_[key])
    if "description" in input_:
        return str(input_["description"])
    return ", ".join(list(input_.keys())[:3])


def _extract_tool_result_summary(obj: dict, block: dict) -> str:
    """Extract a summary string from a tool_result block."""
    tool_use_result = obj.get("tool_use_result")
    if isinstance(tool_use_result, dict):
        if tool_use_result.get("type") == "text":
            file_info = tool_use_result.get("file", {})
            file_path = file_info.get("filePath")
            if file_path:
                lines = file_info.get("totalLines", 0)
                return f"{file_path} ({lines} lines)"
    elif isinstance(tool_use_result, str):
        return tool_use_result[:80]

    content = block.get("content", "")
    if isinstance(content, str):
        return content[:80]
    return ""
