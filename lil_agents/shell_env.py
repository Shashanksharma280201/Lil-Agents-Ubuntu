"""
shell_env.py — Login-shell PATH capture and binary discovery.

Port of ShellEnvironment.swift. Spawns bash -l -i -c env to capture the
user's full login-shell environment so that GUI-launched instances can find
binaries in ~/.local/bin, nvm paths, etc. Results are cached after first call.
"""
import os
import subprocess
from functools import lru_cache
from typing import Optional

# Vars that must be scrubbed from subprocess env (Pitfall 3 — nested Claude session)
_CLAUDE_CODE_VARS = {
    "CLAUDECODE",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_SSE_PORT",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CODE_SESSION_ID",
}

# Fallback binary locations (mirrors ShellEnvironment.swift essentialPaths)
_FALLBACK_DIRS = [
    os.path.expanduser("~/.local/bin"),
    os.path.expanduser("~/.local/share/claude/bin"),
    "/usr/local/bin",
    "/usr/bin",
    "/bin",
]


@lru_cache(maxsize=1)
def resolve_shell_env() -> dict:
    """
    Spawn bash -l -i -c env to capture the user's login-shell environment.
    Returns the captured env dict; falls back to os.environ on failure.
    Cached after first successful call (lru_cache).
    """
    try:
        result = subprocess.run(
            ["/bin/bash", "-l", "-i", "-c",
             "echo '---ENV_START---' && env && echo '---ENV_END---'"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        output = result.stdout
        start = output.find("---ENV_START---\n")
        end = output.find("\n---ENV_END---")
        if start != -1 and end != -1:
            env_block = output[start + len("---ENV_START---\n"):end]
            env: dict = {}
            for line in env_block.splitlines():
                if "=" in line:
                    k, _, v = line.partition("=")
                    env[k] = v
            if env:
                return env
    except Exception:
        pass
    return dict(os.environ)


def find_binary(name: str, shell_env: Optional[dict] = None) -> Optional[str]:
    """
    Locate a binary by name. Searches login-shell PATH first, then fallbacks.
    Returns the absolute path or None if not found.
    """
    env = shell_env or resolve_shell_env()
    search_path = env.get("PATH", "")
    for dir_ in search_path.split(":"):
        if not dir_:
            continue
        candidate = os.path.join(dir_, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    for dir_ in _FALLBACK_DIRS:
        candidate = os.path.join(dir_, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def build_clean_env(extra_paths: list = None) -> dict:
    """
    Build a subprocess environment dict suitable for spawning claude/gemini.

    - Starts from login-shell env (full PATH)
    - Removes CLAUDECODE and all CLAUDE_CODE_* vars (Pitfall 3)
    - Sets TERM=dumb, NO_COLOR=1, FORCE_COLOR=0 (Pitfall 14 — suppress ANSI in NDJSON)
    - Prepends any extra_paths to PATH
    """
    env = dict(resolve_shell_env())

    # Prepend extra paths (e.g. nvm bin dir passed at session start)
    if extra_paths:
        current_path = env.get("PATH", "/usr/bin:/bin")
        new_paths = [p for p in extra_paths if p not in current_path]
        if new_paths:
            env["PATH"] = ":".join(new_paths) + ":" + current_path

    # Strip nested Claude Code session markers
    for key in _CLAUDE_CODE_VARS:
        env.pop(key, None)

    # Prevent ANSI escape sequences from corrupting NDJSON output
    env["TERM"] = "dumb"
    env["NO_COLOR"] = "1"
    env["FORCE_COLOR"] = "0"

    return env
