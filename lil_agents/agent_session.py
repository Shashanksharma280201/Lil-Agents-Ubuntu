"""
agent_session.py — Provider enum, message types, and session ABC for lil-agents.

Port of AgentSession.swift / AgentProvider enum. Defines the shared interface
that ClaudeSession and GeminiSession implement. Provider detection (PROV-01)
is done via the synchronous detect_providers() helper which calls find_binary()
from shell_env.

Usage:
    from lil_agents.agent_session import (
        AgentProvider, AgentMessage, MessageRole, AgentSession, detect_providers
    )

    available = detect_providers()
    # {'claude': True, 'gemini': False}

    session = AgentProvider.CLAUDE.create_session()
    session.on_text = lambda t: print(t, end="", flush=True)
    session.on_turn_complete = lambda: print("\\n[done]")
    session.start()
    session.send("Hello!")
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Dict, List, Optional


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------

class AgentProvider(Enum):
    CLAUDE = "claude"
    GEMINI = "gemini"

    # ---- metadata ----------------------------------------------------------

    @property
    def display_name(self) -> str:
        return {"claude": "Claude", "gemini": "Gemini"}[self.value]

    @property
    def binary_name(self) -> str:
        return self.value

    @property
    def install_instructions(self) -> str:
        if self == AgentProvider.CLAUDE:
            return (
                "Claude CLI is not installed.\n\n"
                "To install, run:\n"
                "  curl -fsSL https://claude.ai/install.sh | sh\n\n"
                "Or download from https://claude.ai/download"
            )
        else:  # GEMINI
            return (
                "Gemini CLI is not installed.\n\n"
                "To install, run:\n"
                "  npm install -g @google/gemini-cli\n\n"
                "Then authenticate:\n"
                "  gemini auth"
            )

    def create_session(self) -> "AgentSession":
        """Instantiate the correct session class for this provider."""
        if self == AgentProvider.CLAUDE:
            from .claude_session import ClaudeSession
            return ClaudeSession()
        else:
            from .gemini_session import GeminiSession
            return GeminiSession()


# ---------------------------------------------------------------------------
# Message types
# ---------------------------------------------------------------------------

class MessageRole(Enum):
    USER        = "user"
    ASSISTANT   = "assistant"
    ERROR       = "error"
    TOOL_USE    = "tool_use"
    TOOL_RESULT = "tool_result"


@dataclass
class AgentMessage:
    """Single entry in the session history list."""
    role: MessageRole
    text: str


# ---------------------------------------------------------------------------
# Session ABC
# ---------------------------------------------------------------------------

class AgentSession(ABC):
    """
    Abstract base class for AI provider sessions.

    Subclasses manage a subprocess (or async request) and deliver events via
    the callback attributes below. All callbacks are invoked on the GTK main
    thread (via GLib.idle_add) so they can safely update UI state.

    Typical usage:
        session = AgentProvider.CLAUDE.create_session()
        session.on_text = lambda text: chat_view.append(text)
        session.on_turn_complete = lambda: show_done_indicator()
        session.start()
        session.send("Write me a haiku about Linux.")
    """

    # Callbacks — set by the consumer before start()
    on_text:           Optional[Callable[[str], None]]              = None
    on_error:          Optional[Callable[[str], None]]              = None
    on_tool_use:       Optional[Callable[[str, dict], None]]        = None
    on_tool_result:    Optional[Callable[[str, bool], None]]        = None
    on_session_ready:  Optional[Callable[[], None]]                 = None
    on_turn_complete:  Optional[Callable[[], None]]                 = None
    on_process_exit:   Optional[Callable[[], None]]                 = None

    @property
    @abstractmethod
    def is_running(self) -> bool:
        """True while the underlying process is alive and accepting input."""

    @property
    @abstractmethod
    def is_busy(self) -> bool:
        """True while a turn is in progress (between send() and on_turn_complete)."""

    @property
    @abstractmethod
    def history(self) -> List[AgentMessage]:
        """Full message history for this session (persists for popover replay)."""

    @abstractmethod
    def start(self) -> None:
        """
        Find the CLI binary, spawn the subprocess (if needed), and register
        background reader. Fires on_session_ready when the session is ready
        to accept messages.
        """

    @abstractmethod
    def send(self, message: str) -> None:
        """
        Send a user message to the active session. May queue if the session
        is still starting.
        """

    @abstractmethod
    def terminate(self) -> None:
        """
        Kill the subprocess and clean up resources. Safe to call multiple times.
        No further callbacks will fire after terminate().
        """


# ---------------------------------------------------------------------------
# Provider detection (PROV-01)
# ---------------------------------------------------------------------------

def detect_providers() -> Dict[str, bool]:
    """
    Scan the login-shell PATH for available provider binaries.

    Returns a dict mapping provider value strings to booleans:
        {'claude': True, 'gemini': False}

    This is a blocking call — run once at startup (before the main loop),
    not on every tick.
    """
    from .shell_env import find_binary
    result: Dict[str, bool] = {}
    for provider in AgentProvider:
        path = find_binary(provider.binary_name)
        result[provider.value] = path is not None
    return result
