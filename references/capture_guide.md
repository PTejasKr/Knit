# Knit — Browser MCP, UI Recording & 3D Capture Guide

Use the lightest path that already works in your CLI environment.

## 1. Live Browser MCP (Preferred when attached in Claude Code / Hermes)
If a Browser MCP (`playwright`, `chrome-devtools`, `puppeteer`) is active:
1. Open the app URL (`http://localhost:PORT` or deployed link).
2. Click through 2–4 real user states (landing → core action → result → edge/detail).
3. Save screenshots directly to `<video_dir>/assets/` (`ui_home.png`, `ui_action.png`, `ui_result.png`).
4. For web 3D viewers (Three.js, Spline, Babylon, `<model-viewer>`, CAD), drag to orbit 3–4 angles (`3d_hero.png`, `3d_side.png`, `3d_top.png`) and save each to `assets/`.

## 2. Automated Recording & 3D Orbit (`scripts/capture_ui.py`)
Most browser MCPs only take still screenshots. Use `capture_ui.py` to record real **MP4 walkthrough clips** or **3D turntables** (reuses installed Chrome/Edge via `playwright`):

```bash
# Install once if missing (no browser download needed if Chrome/Edge exists)
pip install playwright

# Discover visible interactive controls first (so plan.json selectors never guess)
python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000" "<video_dir>" --discover

# Capture UI screenshots + ui_walkthrough.mp4 (includes visible cursor & click ripples)
python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000" "<video_dir>" --record

# Scripted multi-step flow (click/fill/hover/scroll/wait/orbit/shot)
python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000" "<video_dir>" --plan plan.json --record

# 3D WebGL / CAD viewer turntable (4 angles + 3d_turntable.mp4)
python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000/viewer" "<video_dir>" --orbit --record
```

Then use the recorded clip directly inside `storyboard.json` — Knit plays `.mp4`/`.webm`/`.mov` files natively inside `media_showcase`, `marquee_focus`, `compare_cards`, and `article_highlight`:

```json
{
  "type": "marquee_focus",
  "image": "ui_walkthrough.mp4",
  "badge": "LIVE DEMO",
  "narration": "Here it runs live right inside the browser."
}
```

## 3. Local 3D Model Files (`.glb`, `.gltf`, `.obj`, `.stl`, `.blend`)
- **If Blender is installed** (`blender --background`): render a quick PNG turntable into `<video_dir>/assets/` and stitch with `ffmpeg`, or render `turntable.mp4` directly:
  ```bash
  blender --background scene.blend --render-output "<video_dir>/assets/frame_####" --render-anim
  ```
- **If Blender isn't installed**: open the `.glb`/`.gltf` in any lightweight `<model-viewer>` / Three.js HTML page and run `capture_ui.py --orbit --record` to grab both stills and `3d_turntable.mp4`.
- Or drop renders straight from Spline / Blender / Pacdora / CAD into `<video_dir>/assets/` and run `render_video.py`.
