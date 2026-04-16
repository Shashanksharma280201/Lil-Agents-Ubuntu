"""
sound_player.py — Non-blocking sound playback for lil-agents.

Port of the sound-playing logic in WalkerCharacter.swift.

Plays one of 9 ping sounds (assets/sounds/ping-aa.mp3 … ping-jj.m4a)
at random, never repeating the same sound twice in a row (SND-01, SND-02).

Playback is done via a subprocess call to `paplay` (PulseAudio, standard on
Ubuntu) or `mpg123` / `ffplay` as fallbacks, so no Python audio library
dependency is needed (SND-03 — respects system audio routing).

Thread model: playback is fire-and-forget in a daemon subprocess.
              No blocking; the GTK main thread is not affected.

Requirements: SND-01, SND-02, SND-03
"""
from __future__ import annotations

import os
import random
import subprocess
from pathlib import Path
from typing import List, Optional

# Path to bundled sound files
_SOUNDS_DIR = Path(__file__).parent.parent / "assets" / "sounds"

# Supported players in preference order
_PLAYERS = [
    ("paplay",  lambda f: ["paplay", str(f)]),
    ("mpg123",  lambda f: ["mpg123", "-q", str(f)]),
    ("ffplay",  lambda f: ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(f)]),
    ("aplay",   lambda f: ["aplay", "-q", str(f)]),
]


def _find_player() -> Optional[str]:
    """Return the name of the first available audio player."""
    import shutil
    for name, _ in _PLAYERS:
        if shutil.which(name):
            return name
    return None


def _player_cmd(player_name: str, filepath: Path) -> List[str]:
    for name, builder in _PLAYERS:
        if name == player_name:
            return builder(filepath)
    return []


class SoundPlayer:
    """
    Plays ping sounds at random without immediate repetition.

    Usage::
        player = SoundPlayer()
        player.play()            # plays a random ping sound
        player.enabled = False   # mute (SND-03)
        player.enabled = True    # unmute
    """

    def __init__(self) -> None:
        self.enabled: bool = True

        # Discover sound files
        self._sounds: List[Path] = sorted(_SOUNDS_DIR.glob("ping-*"))
        if not self._sounds:
            print("[sound_player] WARNING: No ping sounds found in assets/sounds/")

        self._last_index: Optional[int] = None
        self._player_name: Optional[str] = _find_player()

        if self._player_name is None:
            print(
                "[sound_player] WARNING: No audio player found "
                "(paplay / mpg123 / ffplay / aplay). Sounds disabled."
            )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def play(self) -> None:
        """
        Play a random sound, never repeating the immediately previous one.
        Non-blocking — spawns a daemon subprocess and returns immediately.

        Does nothing if:
          - sounds are disabled (self.enabled = False)
          - no sound files were found
          - no supported audio player is installed
        """
        if not self.enabled:
            return
        if not self._sounds or self._player_name is None:
            return

        idx = self._pick_index()
        self._last_index = idx
        sound_file = self._sounds[idx]

        cmd = _player_cmd(self._player_name, sound_file)
        if not cmd:
            return

        try:
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
        except (OSError, FileNotFoundError):
            pass   # Player disappeared; ignore silently

    def play_completion(self) -> None:
        """Alias for play() — used when a session turn completes."""
        self.play()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _pick_index(self) -> int:
        """Return a random index, avoiding the last one played (SND-02)."""
        n = len(self._sounds)
        if n == 1:
            return 0
        candidates = [i for i in range(n) if i != self._last_index]
        return random.choice(candidates)
