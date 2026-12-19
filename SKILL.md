---
name: knit
description: Use when turning a project, screenshots, photos, or idea into a fast-paced kinetic demo or explainer MP4 with documentary narration, visual diagrams, and editorial transitions
---

# Knit

Generates 24fps H.264 MP4 demo/explainer videos using **minimal tokens**: Claude writes only a tiny `storyboard.json` (~50–90 lines); local Python scripts handle asset extraction, `edge-tts` narration, word-synced captions, procedural SFX, animations, and rendering.

No React/Remotion/AE boilerplate needed.

## Workflow (3 commands)

1. **Gather or extract images** (copies usable PNG/JPG/WebP/video keyframes into `<video_dir>/assets/` + compact `manifest.json`):
   ```bash
   python "<SKILL_DIR>/scripts/extract_assets.py" "<project_or_images_dir>" "<video_dir>" --extract-frames
   ```
   Or tell the user to drop photos/screenshots directly into `<video_dir>/assets/`. Missing image slots render cleanly as labeled wireframe placeholders so timing can be previewed immediately.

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
  "fps": 24,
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

- **Accents:** `green` (`#76B900`), `red` (`#CC222A`), `amber` (`#F5A623`), `yellow` (`#FFE030`), `cyan` (`#29B6F6`), or `#RRGGBB`.
- **Transitions:** `split_invert` (signature 50/50 luma-invert wipe), `glitch_invert` (negative + slice shift + RGB split), `ink_splatter` (expanding organic blot), `stretch_cut`, `whip_left`, `whip_right`, `flash_white`, `cut`.
- **Scene keys:**
  - `title_echo`: `image`, `title`, `subtitle`, `stroke`
  - `halftone_dossier`: `image`, `title` (gothic header), `subtitle`
  - `article_highlight`: `image`, `source`, `title`, `highlight` (words), `subtitle`, `focus_x`, `focus_y`
  - `marquee_focus`: `image`, `badge`, `subtitle`
  - `stat_slam`: `value`, `unit`, `kicker`, `accent`
  - `diagram_flow`: `theme` (`paper`/`blueprint`), `title`, `subtitle`, `nodes`: `[{label, sub, image}]` (2–5)
  - `diagram_rays`: `title`, `left_label`, `left_metric`, `right_label`, `right_metric`
  - `compare_cards`: `cards`: `[{value, label, image}]` (2–3)
  - `tile_slam`: `title`, `images` (array; auto-uses `assets/`)
  - `scramble_text`: `title` (short pivot line)
  - `media_showcase`: `image`, `title`, `pills` (up to 4 short words), `desaturate`

## Dependencies

Requires `ffmpeg`/`ffprobe` on PATH and Python packages: `opencv-python`, `pillow`, `numpy`, `edge-tts`. (With `--no-tts`, `edge-tts` is skipped.)

## Quality Rules

- Alternate **Gear A** dark editorial slams with **Gear B** drafting-grid/blueprint explanations — never stack 3 heavy dark scenes or 3 slow diagrams in a row.
- Keep narration crisp, conversational, curiosity-first (see `references/storyboard_guide.md`). No filler intros ("Welcome back", "In this video").
- Verify `output.mp4` exists and inspect a quick contact sheet of key frames if visuals look uncertain.
