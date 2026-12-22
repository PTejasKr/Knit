---
name: knit
description: Use when turning a project, screenshots, photos, clips, or idea into a fast-paced narrated demo or explainer MP4 with preset styles, visual diagrams, and editorial transitions
---

# Knit

Generates **30 fps (or 60 fps) BT.709 stereo H.264 MP4** demo/explainer videos using **minimal tokens**: Claude writes only a tiny `storyboard.json` (~50–90 lines); local Python scripts handle preset styling, asset extraction, optional CC web images, browser/3D capture, `edge-tts` narration with behavioral prosody, neural `WordBoundary` captions, `.srt` export, two-pass `loudnorm`, and rendering.

`<SKILL_DIR>` is the directory containing this `SKILL.md` (use `python3` if `python` isn't mapped on macOS/Linux).

## Step 0 — Ask First (Save Tokens, Hit the Right Vibe)

If the user hasn't already chosen a style/source/platform, ask **one concise question** before generating:
1. **Preset** (`presets/*.json`, see `references/presets_guide.md`):
   - `minimal` — clean airy motion, lesser text, calm tone
   - `funky` — tall punchy fonts, micro-wiggle, fast whips, sudden zoom-break punches (defaults 9:16)
   - `high_impact` — dark editorial slams, halftone & torn-paper cutouts, glitch/split-invert wipes
   - `business` — executive slate/blue framing, measured authority, zero gimmicks
2. **Media source:** project folder / Browser MCP / 3D orbit / free CC web images (`fetch_images.py`)
3. **Platform:** `youtube` · `reel` · `tiktok` · `x` · `web`

If the user pastes a 2–3 page brief, **compress it** to a 5–8 beat outline (never echo it back), run at most **one** quick web search if the genre isn't obvious, then go straight to `storyboard.json`.

## Workflow (3 commands)

1. **Gather assets, capture live UI, fetch CC web images, or grab 3D renders** into `<video_dir>/assets/`:
   ```bash
   python "<SKILL_DIR>/scripts/extract_assets.py" "<project_dir>" "<video_dir>" --extract-frames
   python "<SKILL_DIR>/scripts/fetch_images.py" "<search query>" "<video_dir>" --count 3
   python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000" "<video_dir>" --discover
   python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000" "<video_dir>" --record
   python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000/3d" "<video_dir>" --orbit --record
   ```
   Or use an active Browser MCP (`playwright` / `chrome-devtools` / `puppeteer`) to save PNGs into `assets/`. See `references/capture_guide.md`.

2. **Write `<video_dir>/storyboard.json`** — follow the 6-beat arc (`references/storyboard_guide.md`):
   - **Gear A (fast):** `title_echo`, `halftone_dossier`, `article_highlight`, `marquee_focus`, `stat_slam`, `tile_slam`, `scramble_text`, `media_showcase`
   - **Gear B (visual proof):** `diagram_flow`, `diagram_rays`, `compare_cards`

3. **Render MP4 + `.srt` sidecar + auto QA:**
   ```bash
   python "<SKILL_DIR>/scripts/render_video.py" "<video_dir>" --preset high_impact --platform youtube
   ```
   Flags: `--preset minimal|funky|high_impact|business`, `--platform youtube|reel|tiktok|x|web`, `--hw` (auto GPU encoder), `--preview` (fast 540p draft), `--no-tts`, `--no-sfx`.

## Compact `storyboard.json` Schema

```json
{
  "preset": "high_impact",
  "aspect": "16:9",
  "fps": 30,
  "vibe": "auto",
  "captions": true,
  "scenes": [
    {"type": "title_echo", "image": "hero.png", "title": "Meet Acme", "subtitle": "Sub-second search", "narration": "Most search tools scan everything. This skips ninety-eight percent."},
    {"type": "marquee_focus", "clip": "ui_walkthrough.mp4", "clip_start": 4.0, "clip_end": 12.0, "badge": "LIVE", "narration": "Watch it return results in twelve milliseconds."}
  ]
}
```

## Options

- **Aspects:** `16:9`, `9:16`, `1:1`, `4:5`. **Fonts (`"font_pair"`):** `swiss`, `editorial`, `brutalist` (bundled SIL OFL).
- **Audio (`references/audio_vibe_guide.md`):** `"vibe"` (`auto`/`curiosity`/`investigative`/`hype`/`calm`), optional `"audio_ref"` (matches energy/rate/brightness), optional `"music_track"` (vibe-EQ + stereo widening + sidechain ducking).
- **Shapes (`"shape"`):** `circle`, `hex`, `octagon`, `wafer`, `arch`, `pill`, `diamond`, `torn`, `rect` (+ auto-preserved PNG alpha).
- **Transitions:** `split_invert`, `torn_wipe`, `push_left`, `push_up`, `zoom_blur`, `glitch_invert`, `ink_splatter`, `stretch_cut`, `whip_left`, `whip_right`, `flash_white`, `fade`, `cut`.
- **Clip trimming:** `"clip_start"` / `"clip_end"` (seconds) in `marquee_focus`, `media_showcase`, `article_highlight`, `compare_cards` (sequential reader — smooth playback).

## Quality & Dependencies

Requires `ffmpeg`/`ffprobe` on PATH + `opencv-python`, `pillow`, `numpy`, `edge-tts` (optional: `playwright` for `capture_ui.py`). Outputs **BT.709 stereo 48 kHz MP4**, `<output>.srt`, plus `.render_cache/qa_sheet.jpg`, `poster.png`, and `timeline.json`.
