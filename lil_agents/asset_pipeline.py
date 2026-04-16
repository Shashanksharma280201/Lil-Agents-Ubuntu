"""
asset_pipeline.py — Frame extraction and asset management for lil-agents.

Extracts PNG sprite frames from macOS .mov walk animations using ffmpeg.
Importable by the animation engine; runnable as __main__ for manual extraction.

Usage:
    python -m lil_agents.asset_pipeline
    # OR with custom source dir:
    MOV_SOURCE_DIR=~/my-assets python -m lil_agents.asset_pipeline
"""

import os
import subprocess
import shutil
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Path constants
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).parent.parent        # /home/shanks/Music/lil-agents
ASSETS_DIR   = PROJECT_ROOT / "assets"
FRAMES_DIR   = ASSETS_DIR / "frames"              # assets/frames/
IDLE_DIR     = ASSETS_DIR / "idle"                # assets/idle/
BRUCE_FRAMES = FRAMES_DIR / "bruce"               # assets/frames/bruce/
JAZZ_FRAMES  = FRAMES_DIR / "jazz"                # assets/frames/jazz/

TOTAL_FRAMES = 241                                 # from .mov metadata (24fps, ~10s)
FFMPEG       = "/usr/bin/ffmpeg"
FRAME_PATTERN = "{char}_frame_%04d.png"

# ---------------------------------------------------------------------------
# Main API
# ---------------------------------------------------------------------------

def ensure_assets(mov_source_dir=None):
    """
    Ensure all sprite assets exist in the assets/ directory.

    Extracts PNG frames from .mov files if not already present.
    Copies bruce-hang.png idle frame if not already present.

    Args:
        mov_source_dir: Path or str to directory containing .mov files.
                       If None, reads MOV_SOURCE_DIR env var or defaults to
                       ~/Downloads/lil-agents-assets/

    Returns:
        dict with keys:
            bruce_frames: int — number of bruce frame PNGs found
            jazz_frames:  int — number of jazz frame PNGs found
            idle_ok:      bool — True if bruce-hang.png exists
            all_ok:       bool — True if all assets are present and complete
    """
    # Create directory structure
    BRUCE_FRAMES.mkdir(parents=True, exist_ok=True)
    JAZZ_FRAMES.mkdir(parents=True, exist_ok=True)
    IDLE_DIR.mkdir(parents=True, exist_ok=True)

    # Resolve source directory
    if mov_source_dir is None:
        env_dir = os.environ.get("MOV_SOURCE_DIR")
        if env_dir:
            mov_source_dir = Path(env_dir).expanduser()
        else:
            mov_source_dir = Path.home() / "Downloads" / "lil-agents-assets"
    else:
        mov_source_dir = Path(mov_source_dir).expanduser()

    bruce_ok = _extract_walk_frames("bruce", mov_source_dir)
    jazz_ok  = _extract_walk_frames("jazz",  mov_source_dir)
    idle_ok  = _copy_idle_frame(mov_source_dir)

    result = {
        "bruce_frames": len(list(BRUCE_FRAMES.glob("*.png"))),
        "jazz_frames":  len(list(JAZZ_FRAMES.glob("*.png"))),
        "idle_ok":      idle_ok,
        "all_ok":       bruce_ok and jazz_ok and idle_ok,
    }
    return result


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _extract_walk_frames(char: str, mov_source_dir: Path) -> bool:
    """
    Extract frames for one character from their .mov file.
    Returns True if frames exist (either already extracted or freshly extracted).
    """
    frames_dir = BRUCE_FRAMES if char == "bruce" else JAZZ_FRAMES
    existing = list(frames_dir.glob("*.png"))

    if len(existing) >= TOTAL_FRAMES:
        print(f"[asset_pipeline] {char.title()} frames already extracted ({len(existing)} frames), skipping.")
        return True

    mov_path = mov_source_dir / f"walk-{char}-01.mov"

    if not mov_path.exists():
        _print_missing_mov_instructions(char, mov_source_dir)
        return False

    print(f"[asset_pipeline] Extracting frames for {char.title()} from {mov_path} ...")
    out_pattern = str(frames_dir / FRAME_PATTERN.format(char=char))

    cmd = [
        FFMPEG,
        "-i", str(mov_path),
        "-vf", "scale=iw:ih",      # preserve native 1080x1920
        "-pix_fmt", "rgba",        # RGBA output for transparency
        out_pattern,
        "-y",                      # overwrite partial files
        "-loglevel", "warning",    # suppress verbose ffmpeg output
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"[asset_pipeline] ERROR: ffmpeg failed for {char}:", file=sys.stderr)
        print(result.stderr, file=sys.stderr)
        return False

    extracted = len(list(frames_dir.glob("*.png")))
    print(f"[asset_pipeline] Extracted {extracted} frames for {char.title()}.")
    return extracted >= TOTAL_FRAMES


def _copy_idle_frame(mov_source_dir: Path) -> bool:
    """
    Copy bruce-hang.png to assets/idle/. Returns True if file is present after attempt.
    """
    dest = IDLE_DIR / "bruce-hang.png"

    if dest.exists():
        return True

    # Try primary location, then parent directory as fallback
    candidates = [
        mov_source_dir / "bruce-hang.png",
        mov_source_dir.parent / "bruce-hang.png",
    ]

    for src in candidates:
        if src.exists():
            shutil.copy(str(src), str(dest))
            print(f"[asset_pipeline] Copied bruce-hang.png from {src}")
            return True

    _print_missing_idle_instructions(mov_source_dir)
    return False


def _print_missing_mov_instructions(char: str, mov_source_dir: Path) -> None:
    print(
        f"\n[asset_pipeline] ERROR: walk-{char}-01.mov not found.\n"
        f"To extract sprite frames, you need the macOS lil-agents source assets.\n"
        f"  1. Copy walk-bruce-01.mov, walk-jazz-01.mov, and bruce-hang.png to:\n"
        f"       {mov_source_dir}/\n"
        f"     OR set MOV_SOURCE_DIR=/path/to/dir and re-run.\n"
        f"  2. Run: python -m lil_agents.asset_pipeline\n"
        f"  3. The app will use colored-rectangle placeholders until frames are extracted.\n",
        file=sys.stderr,
    )


def _print_missing_idle_instructions(mov_source_dir: Path) -> None:
    print(
        f"\n[asset_pipeline] WARNING: bruce-hang.png not found.\n"
        f"Copy bruce-hang.png to {mov_source_dir}/ or set MOV_SOURCE_DIR.\n"
        f"The idle (pausing) animation will use a placeholder rectangle.\n",
        file=sys.stderr,
    )


# ---------------------------------------------------------------------------
# __main__ entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    result = ensure_assets()
    print(f"\nAsset pipeline result: {result}")
    sys.exit(0 if result["all_ok"] else 1)
