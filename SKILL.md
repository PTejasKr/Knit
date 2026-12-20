---
name: knit
description: Use when turning a project, screenshots, photos, or idea into a fast-paced kinetic demo or explainer MP4 with documentary narration, visual diagrams, and editorial transitions
---

# Knit

Generates 30fps H.264 MP4 demo/explainer videos using **minimal tokens**: Claude writes only a tiny `storyboard.json` (~50–90 lines); local Python scripts handle asset extraction, `edge-tts` narration, word-synced captions, procedural SFX, tactile paper/torn-edge textures, bundled SIL-OFL poster fonts, and rendering.

No React/Remotion/AE boilerplate needed.

`<SKILL_DIR>` is the directory containing this `SKILL.md` (use `python3` if `python` isn't mapped on macOS/Linux).

## Workflow (3 commands)

1. **Gather assets, capture live UI, or grab 3D renders** into `<video_dir>/assets/`:
   - **From a project folder / recordings:**
     ```bash
     python "<SKILL_DIR>/scripts/extract_assets.py" "<project_or_images_dir>" "<video_dir>" --extract-frames
     ```
   - **From a live app / browser MCP:** If a Browser MCP (Playwright / Chrome DevTools / Puppeteer) is active in Claude Code or Hermes, click through 2–4 states (or orbit the 3D viewer) and save PNGs straight into `<video_dir>/assets/`.
   - **Record live walkthrough MP4 or 3D turntable** (uses existing Chrome/Edge; see `references/capture_guide.md` for `plan.json` & local Blender `.glb`/`.blend` renders):
     ```bash
     python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000" "<video_dir>" --record
     python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000/3d" "<video_dir>" --orbit --record
     ```
   Or drop PNG/JPG/WebP **or `.mp4`/`.webm`/`.mov` clips** directly into `<video_dir>/assets/`. Missing slots render cleanly as labeled wireframe placeholders.

2. **Write `<video_dir>/storyboard.json`** — follow the 6-beat Veritasium demo arc (`references/storyboard_guide.md`):
   - **Gear A (fast, 1.5–3s):** `title_echo`, `halftone_dossier`, `article_highlight`, `marquee_focus`, `stat_slam`, `tile_slam`, `scramble_text`, `media_showcase`
   - **Gear B (visual proof, 4–9s):** `diagram_flow`, `diagram_rays`, `compare_cards`
   - Proofread every word of `narration`, `title`, and `subtitle` (captions come directly from `narration`!).

3. **Render MP4** (auto-sizes each scene to its voiceover — zero dead air):
   ```bash
   python "<SKILL_DIR>/scripts/render_video.py" "<video_dir>/storyboard.json" "<video_dir>/output.mp4"
   ```
   Flags: `--preview` (fast 540p draft), `--no-tts` (silent timing check), `--no-sfx` (voiceover only).

## Compact `storyboard.json` Schema

```json
{
  "aspect": "16:9",
  "fps": 30,
  "font_pair": "swiss",
  "accent": "green",
  "voice": "en-US-AndrewMultilingualNeural",
  "voice_rate": "+8%",
  "captions": true,
  "music": true,
  "scenes": [
    {
      "type": "title_echo",
      "image": "hero.png",
      "title": "Meet Acme",
      "subtitle": "Sub-second search",
      "narration": "Most search tools scan everything. This one skips ninety-eight percent of it."
    },
    {
      "type": "diagram_rays",
      "transition": "split_invert",
      "title": "WHY IT STAYS FAST",
      "left_label": "FULL SCAN", "left_metric": "1,400 MS",
      "right_label": "INDEXED",  "right_metric": "12 MS",
      "narration": "Instead of bouncing through every record, the query hits an angled index and jumps straight to the answer."
    }
  ]
}
```

## Available Options

- **Audio & Vibe (`references/audio_vibe_guide.md`):** `"vibe"` (`auto`, `curiosity`, `investigative`, `hype`, `calm`) modulates per-beat `edge-tts` rate/pitch/pauses (Hook lift, Tension depth, Diagram processing gap). Optional `"audio_ref"` matches a reference clip's arousal/brightness/BPM; optional `"music_track"` loops, vibe-EQs, and sidechain-ducks any track under voiceover.
- **Font pairings (`"font_pair"`):** `swiss` (default: Space Grotesk + Anton + Inter + JetBrains Mono + UnifrakturMaguntia), `editorial` (Playfair Display + Bebas Neue + Inter + Space Mono), `brutalist` (Syne + Anton + Inter + Space Mono) — bundled as SIL-OFL `.ttf` in `fonts/`.
- **Accents:** `green` (`#76B900`), `red` (`#CC222A`), `amber` (`#F5A623`), `yellow` (`#FFE030`), `cyan` (`#29B6F6`), or `#RRGGBB`.
- **Transitions:** `split_invert` (signature 50/50 luma-invert wipe), `torn_wipe` (ripped paper sheet edge reveal), `push_left` / `push_up` (paired depth slide), `zoom_blur` (smooth camera punch crossfade), `glitch_invert` (negative + slice shift + RGB split), `ink_splatter` (expanding organic blot), `stretch_cut`, `whip_left`, `whip_right`, `flash_white`, `fade`, `cut`.
- **Cutout shapes (`"shape"`):** `circle`, `hex`, `octagon`, `wafer` (scalloped stamp), `arch`, `pill`, `diamond`, `torn`, `rect` — preserves transparent PNG silhouettes automatically. Defaults: `title_echo`=`arch`, `halftone_dossier`=`hex`, `diagram_flow`=alternating `circle`/`hex`/`wafer`/`arch`/`diamond`, `article_highlight`=`torn`.
- **Scene keys** (`image` or `clip` accepts PNG/JPG/WebP **or live `.mp4`/`.webm`/`.mov` recordings** in `media_showcase`, `marquee_focus`, `article_highlight`, `compare_cards`):
  - `title_echo`: `image`, `title`, `subtitle`, `stroke`, `shape`
  - `halftone_dossier`: `image`, `title` (gothic header), `subtitle`, `shape`
  - `article_highlight`: `image`, `source`, `title`, `highlight` (words), `subtitle`, `shape`, `focus_x`, `focus_y`
  - `marquee_focus`: `image`, `badge`, `subtitle`
  - `stat_slam`: `value`, `unit`, `kicker`, `accent`
  - `diagram_flow`: `theme` (`paper`/`blueprint`), `title`, `subtitle`, `shape`, `nodes`: `[{label, sub, image, shape}]` (2–5)
  - `diagram_rays`: `title`, `left_label`, `left_metric`, `right_label`, `right_metric`
  - `compare_cards`: `cards`: `[{value, label, image}]` (2–3)
  - `tile_slam`: `title`, `images` (array; auto-uses `assets/`)
  - `scramble_text`: `title` (short pivot line)
  - `media_showcase`: `image`, `title`, `pills` (up to 4 short words), `desaturate`

## Dependencies

Requires `ffmpeg`/`ffprobe` on PATH and Python packages: `opencv-python`, `pillow`, `numpy`, `edge-tts`. Optional: `playwright` for `capture_ui.py` (reuses installed Chrome/Edge — no browser download needed). With `--no-tts`, `edge-tts` is skipped.

## Quality Rules

- Alternate **Gear A** dark editorial slams with **Gear B** drafting-grid/blueprint explanations — never stack 3 heavy dark scenes or 3 slow diagrams in a row.
- Keep narration crisp, conversational, curiosity-first (see `references/storyboard_guide.md`). No filler intros ("Welcome back", "In this video").
- Verify `output.mp4` exists and inspect the auto-generated `.render_cache/qa_sheet.jpg` (plus `poster.png` and `timeline.json`) emitted on every render.
