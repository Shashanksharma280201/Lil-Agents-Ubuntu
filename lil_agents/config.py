"""
config.py — JSON settings persistence for lil-agents.

Port of macOS UserDefaults (WalkerCharacter.swift + LilAgentsApp.swift).
Settings are stored at ~/.config/lil-agents/config.json.
"""
import json
import os
from dataclasses import dataclass, field, asdict
from typing import Literal

CONFIG_PATH = os.path.expanduser("~/.config/lil-agents/config.json")


@dataclass
class AppConfig:
    default_provider: Literal["claude", "gemini"] = "claude"
    theme: Literal["peach", "midnight", "cloud", "moss"] = "peach"
    sounds_enabled: bool = True
    onboarding_complete: bool = False
    bruce_visible: bool = True
    jazz_visible: bool = True
    character_size: Literal["large", "medium", "small"] = "large"


def load() -> AppConfig:
    """Load config from disk. Returns defaults if file missing or corrupt."""
    try:
        with open(CONFIG_PATH, "r") as f:
            data = json.load(f)
        return AppConfig(**{k: v for k, v in data.items() if k in AppConfig.__dataclass_fields__})
    except (FileNotFoundError, json.JSONDecodeError, TypeError):
        return AppConfig()


def save(cfg: AppConfig) -> None:
    """Persist config to disk. Creates ~/.config/lil-agents/ if needed."""
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(asdict(cfg), f, indent=2)
