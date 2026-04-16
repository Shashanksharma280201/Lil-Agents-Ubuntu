"""
asset_pipeline.py — Frame extraction and asset management for lil-agents.

Extracts PNG sprite frames from macOS .mov walk animations using ffmpeg.
Importable by the animation engine; runnable as __main__ for manual extraction.

Usage:
    python -m lil_agents.asset_pipeline
    # OR with custom source dir:
    MOV_SOURCE_DIR=~/my-assets python -m lil_agents.asset_pipeline

Source .mov files expected:
    walk-ali-01.mov   (originally walk-bruce-01.mov from macOS source)
    walk-adi-01.mov   (originally walk-jazz-01.mov from macOS source)
    ali-hang.png      (originally bruce-hang.png from macOS source)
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
ALI_FRAMES   = FRAMES_DIR / "ali"                 # assets/frames/ali/
ADI_FRAMES   = FRAMES_DIR / "adi"                 # assets/frames/adi/

TOTAL_FRAMES = 241                                 # from .mov metadata (24fps, ~10s)
FFMPEG       = "/usr/bin/ffmpeg"
FRAME_PATTERN = "{char}_frame_%04d.png"

# Original filenames from macOS source repo (fallback if renamed files not found)
_MOV_ORIGINALS = {"ali": "walk-bruce-01.mov", "adi": "walk-jazz-01.mov"}
_IDLE_ORIGINALS = {"ali": "bruce-hang.png"}

# ---------------------------------------------------------------------------
# Main API
# ---------------------------------------------------------------------------

def ensure_assets(mov_source_dir=None):
    """
    Ensure all sprite assets exist in the assets/ directory.

    Extracts PNG frames from .mov files if not already present.
    Copies ali-hang.png idle frame if not already present.

    Args:
        mov_source_dir: Path or str to directory containing .mov files.
                       If None, reads MOV_SOURCE_DIR env var or defaults to
                       ~/Downloads/lil-agents-assets/

    Returns:
        dict with keys:
            ali_frames: int — number of ali frame PNGs found
            adi_frames: int — number of adi frame PNGs found
            idle_ok:    bool — True if ali-hang.png exists
            all_ok:     bool — True if all assets are present and complete
    """
    # Create directory structure
    ALI_FRAMES.mkdir(parents=True, exist_ok=True)
    ADI_FRAMES.mkdir(parents=True, exist_ok=True)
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

    ali_ok = _extract_walk_frames("ali", mov_source_dir)
    adi_ok = _extract_walk_frames("adi", mov_source_dir)
    idle_ok = _copy_idle_frame(mov_source_dir)

    result = {
        "ali_frames": len(list(ALI_FRAMES.glob("*.png"))),
        "adi_frames": len(list(ADI_FRAMES.glob("*.png"))),
        "idle_ok":    idle_ok,
        "all_ok":     ali_ok and adi_ok and idle_ok,
    }
    return result


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _resolve_mov(char: str, mov_source_dir: Path):
    """
    Find the .mov file for a character.
    Tries the new name first (walk-ali-01.mov), then falls back to the
    original macOS source filename (walk-bruce-01.mov for Ali).
    Returns Path if found, None if not found.
    """
    preferred = mov_source_dir / f"walk-{char}-01.mov"
    if preferred.exists():
        return preferred
    original = mov_source_dir / _MOV_ORIGINALS.get(char, f"walk-{char}-01.mov")
    if original.exists():
        return original
    return None


def _extract_walk_frames(char: str, mov_source_dir: Path) -> bool:
    """
    Extract frames for one character from their .mov file.
    Returns True if frames exist (either already extracted or freshly extracted).
    """
    frames_dir = ALI_FRAMES if char == "ali" else ADI_FRAMES
    existing = list(frames_dir.glob("*.png"))

    if len(existing) >= TOTAL_FRAMES:
        print(f"[asset_pipeline] {char.title()} frames already extracted ({len(existing)} frames), skipping.")
        return True

    mov_path = _resolve_mov(char, mov_source_dir)

    if mov_path is None:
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
    Copy idle hang frame to assets/idle/. Returns True if file is present.
    Accepts ali-hang.png (preferred) or the original bruce-hang.png (fallback).
    """
    dest = IDLE_DIR / "ali-hang.png"

    if dest.exists():
        return True

    # Preferred new name, original macOS name, parent dir fallbacks
    candidates = [
        mov_source_dir / "ali-hang.png",
        mov_source_dir / "bruce-hang.png",
        mov_source_dir.parent / "ali-hang.png",
        mov_source_dir.parent / "bruce-hang.png",
    ]

    for src in candidates:
        if src.exists():
            shutil.copy(str(src), str(dest))
            print(f"[asset_pipeline] Copied idle frame from {src} → {dest}")
            return True

    _print_missing_idle_instructions(mov_source_dir)
    return False


def _print_missing_mov_instructions(char: str, mov_source_dir: Path) -> None:
    original = _MOV_ORIGINALS.get(char, f"walk-{char}-01.mov")
    print(
        f"\n[asset_pipeline] ERROR: walk-{char}-01.mov not found.\n"
        f"To extract sprite frames, copy the macOS lil-agents source assets:\n"
        f"  1. Copy walk-ali-01.mov (or {original}),\n"
        f"         walk-adi-01.mov (or walk-jazz-01.mov),\n"
        f"         and ali-hang.png (or bruce-hang.png) to:\n"
        f"       {mov_source_dir}/\n"
        f"     OR set MOV_SOURCE_DIR=/path/to/dir and re-run.\n"
        f"  2. Run: python -m lil_agents.asset_pipeline\n"
        f"  3. App uses colored-rectangle placeholders until frames are extracted.\n",
        file=sys.stderr,
    )


def _print_missing_idle_instructions(mov_source_dir: Path) -> None:
    print(
        f"\n[asset_pipeline] WARNING: ali-hang.png (or bruce-hang.png) not found.\n"
        f"Copy ali-hang.png to {mov_source_dir}/ or set MOV_SOURCE_DIR.\n"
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
