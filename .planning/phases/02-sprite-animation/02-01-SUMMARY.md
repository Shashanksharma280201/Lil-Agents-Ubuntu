# Plan 02-01 Summary: Asset Pipeline

## Status: COMPLETE

## What was built

### lil_agents/asset_pipeline.py
Frame extraction module. Handles ffmpeg-based PNG extraction from macOS HEVC .mov files.

Constants exported:
- `PROJECT_ROOT`, `ASSETS_DIR`, `FRAMES_DIR`, `IDLE_DIR`
- `BRUCE_FRAMES` = assets/frames/bruce/
- `JAZZ_FRAMES`  = assets/frames/jazz/
- `TOTAL_FRAMES` = 241

`ensure_assets(mov_source_dir=None)` → dict:
- Creates directory structure if missing
- Checks for existing frames (idempotent)
- Extracts from .mov via ffmpeg with `-pix_fmt rgba`
- Copies bruce-hang.png idle frame
- Prints clear instructions if assets are not found
- Returns `{bruce_frames, jazz_frames, idle_ok, all_ok}`

### assets/ directory skeleton
- `assets/frames/bruce/.gitkeep`
- `assets/frames/jazz/.gitkeep`
- `assets/idle/.gitkeep`

### .gitignore
Created with rules to prevent committing 482+ extracted PNG frames.

## Verification results

```
constants OK
ensure_assets() safe without .mov: OK  (prints instructions, returns all_ok=False)
directories OK
```

## Requirements satisfied
- ANIM-01: Sprite asset extraction pipeline exists, handles missing files gracefully
- ANIM-07: Idempotent — skips extraction if frames already present

## Notes
- .mov files must be supplied by user to ~/Downloads/lil-agents-assets/
- App will use colored-rectangle placeholders until frames are extracted
- Extraction path configurable via MOV_SOURCE_DIR env var
