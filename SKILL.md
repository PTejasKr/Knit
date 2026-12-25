---
name: knit
description: Use whenever the user asks for video generation, demo video, explainer video, product walkthrough, reel, YouTube Short, TikTok, animated presentation, student project demo, or Hindi/Hinglish/English narrated MP4 with preset styles, color grading, dynamic font pairing, Head-Tail visual continuity, diagrams, and editorial transitions
---

# Knit

Generates **30 fps (or 60 fps) BT.709 stereo H.264 MP4** demo/explainer videos using **minimal tokens**: Claude writes only a tiny `storyboard.json` (~50–90 lines); local Python scripts handle preset styling, asset extraction, optional CC web images, browser/3D capture, `edge-tts` narration with behavioral prosody, neural `WordBoundary` captions, `.srt` export, two-pass `loudnorm`, and rendering.

`<SKILL_DIR>` is the directory containing this `SKILL.md` (use `python3` if `python` isn't mapped on macOS/Linux).

## Step 0 — Ask Aspect Ratio FIRST (Save Tokens, Hit the Right Format)

Before generating, ask **one concise question** with **Aspect Ratio first and foremost**:
1. **Aspect Ratio (ask first!):**
   - `landscape` / `horizontal` (`16:9` — YouTube, X, LinkedIn)
   - `portrait` / `vertical` (`9:16` — TikTok, Reels, Shorts universal safe box `x:120–780, y:288–1248`)
   - `feed` (`4:5` — IG/FB/LinkedIn feed) · `square` (`1:1`)
2. **Preset** (`presets/*.json`, see `references/presets_guide.md`): `minimal` · `funky` · `high_impact` · `business`
3. **Media source:** project folder / Browser MCP / 3D orbit / free CC web images (`extras/fetch_images.py`)
4. **Platform export:** `youtube` · `reel` · `tiktok` · `x` · `web`

## Addressable Modules (`modules/*.json` — edit anytime, even after generation)

| Module | Controls |
|---|---|
| `modules/layouts.json` | Safe boxes, title/hero/dialogue placement for `16:9`, `9:16`, `4:5`, `1:1` (aliases: `landscape`/`horizontal`/`portrait`/`vertical`/`feed`/`square`) |
| `modules/animations.json` | Spring curves, masked-line stagger, wiggle & sudden-break modes |
| `modules/backdrops.json` | `dark`, `blueprint`, `paper`, `slate`, `cream` (grid, fiber texture, vignette, grain) |
| `modules/transitions.json` | All 12 transitions + `cut` durations, style tags, and SFX mapping |
| `modules/carousels.json` | `compare_cards`, `tile_slam`, and `diagram_flow` spacing, shapes, and dimming |
| `modules/fonts.json` | 7 curated + saved custom font pairs, unlisted-font taxonomy, pairing/clash rules & 6 kinetic editing techniques (`extras/font_pairing.py`) |
| `modules/color_science.json` | 7 filmic Rec.709 color-grading profiles (toe/shoulder roll-off, split-toning, protected vibrance) (`extras/color_grade.py`) |

**Rule override & handover:** Always follow the chosen format's module rules by default. If visual QA (`.render_cache/qa_sheet.jpg` or `--preview --safe-zones`) shows a subject sitting oddly or clipped, override just that scene (`caption_y`, `caption_x`, `focus_x`, `focus_y`, `shape`). **Always run a clean final render (never `--safe-zones`) and hand over the finalized MP4 path, resolution, fps, duration, size, and `.srt` sidecar.**

If the user pastes a 2–3 page brief, **compress it** to a 5–8 beat outline (never echo it back), run at most **one** quick web search if the genre isn't obvious, then go straight to `storyboard.json`.

## Broad Commands (`python "<SKILL_DIR>/scripts/knit.py"`)

`doctor` · `new <dir>` · `check <dir>` · `render <dir>` · `assets` · `capture` · `voice [status|analyze]` · `extras [list|images|fonts|grade|fetch]`

## Workflow (3 commands)

1. **Gather assets, capture live UI, or grab 3D renders** into `<video_dir>/assets/`:
   ```bash
   python "<SKILL_DIR>/scripts/extract_assets.py" "<project_dir>" "<video_dir>" --extract-frames
   python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000" "<video_dir>" --discover
   python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000" "<video_dir>" --record
   python "<SKILL_DIR>/scripts/capture_ui.py" "http://localhost:3000/3d" "<video_dir>" --orbit --record
   ```
   Optional manual extras (never auto-run; see `extras/README.md`, install with `-WithExtras` / `--with-extras`):
   ```bash
   python "<SKILL_DIR>/extras/generate_images.py" --storyboard "<video_dir>/storyboard.json" --qa-continuity
   python "<SKILL_DIR>/extras/fetch_images.py" "<search query>" "<video_dir>" --count 3
   python "<SKILL_DIR>/extras/font_pairing.py" --pair "Georgia+Calibri" --save --verify
   python "<SKILL_DIR>/extras/color_grade.py" --grade in.png out.png --profile editorial_noir
   ```
   Or use an active Browser MCP (`playwright` / `chrome-devtools` / `puppeteer`) to save PNGs into `assets/`. See `references/capture_guide.md`.

2. **Write `<video_dir>/storyboard.json`** — follow the 6-beat arc (`references/storyboard_guide.md`):
   - **Gear A (fast):** `title_echo`, `halftone_dossier`, `article_highlight`, `marquee_focus`, `stat_slam`, `tile_slam`, `scramble_text`, `media_showcase`
   - **Gear B (visual proof):** `diagram_flow`, `diagram_rays`, `compare_cards`

3. **Render MP4 + `.srt` sidecar + auto QA:**
   ```bash
   python "<SKILL_DIR>/scripts/render_video.py" "<video_dir>" --preset high_impact --platform youtube
   ```
   Flags: `--preset minimal|funky|high_impact|business`, `--platform youtube|reel|tiktok|x|web` (`reel`/`tiktok` default to `9:16`; warns if storyboard `aspect` disagrees), `--aspect 16:9|9:16|4:5|1:1` (for `--init` / `knit.py new`), `--narration-lang en|hi|hinglish|...`, `--subtitle-lang en|match` (default `en` — English subtitles even for non-English narration!), `--strict` (enables `--strict-narration` exit 2, `--no-placeholders` exit 3, and `--require-api-images` exit 4), `--tts-engine auto|edge|offline|none` (auto falls back to local OS speech; **fails loudly by default with exit code 2** naming the failing engine), `--allow-silent-tts`, `--allow-placeholders` (missing images fail exit code 3 by default), `--lenient`, `--hw` (probes GPU encoder and falls back to `libx264`), `--preview`, `--safe-zones`, `--no-tts`, `--no-sfx`, `--validate-only`, `--doctor`, `--init <dir>`. Optional extras opt-in (never auto-run): `--with-image-gen`, `--image-engine <backend>`, `--allow-fal-upload` (required before uploading prompts to `fal.run`), `--color-grade <profile>` (default `none`).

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

- **Aspects:** `16:9` (`landscape`/`horizontal`), `9:16` (`portrait`/`vertical`), `4:5` (`feed`), `1:1` (`square`). **Debug overlay:** `--preview --safe-zones` (auto-disabled on final export!).
- **Fonts & Dynamic Pairing (`"font_pair"` / `"fonts"`, see `references/typography_guide.md`):** Built-in `swiss`, `editorial`, `brutalist`, `cinema_noir`, `tech_mono`, `retro_poster`, `humanist_calm` (10 bundled SIL-OFL fonts incl. Devanagari fallback) — **or pass any unlisted OS/bundled font** (`"Georgia"`, `"Georgia+Calibri"`, or `{"name": "brand", "display": "Bodoni MT", "body": "Segoe UI", "save": true}`) to auto-classify, check contrast clashes, synthesize a 7-role pair on the fly, and optionally save into `modules/fonts.json`.
- **Visual Craft & Head-Tail Continuity (`extras/generate_images.py`, `presets/visual_styles.json`, `references/visual_craft_guide.md`):** Add `"world_bible"` + `"subjects"` anchors and per-scene `"image_prompt"` / `"visual"` (`role`: `anchor|head|bridge|tail`, `delta`, `chain_from_prev`, `perspective`, `lighting`, `harmony`). Supports Nano Banana (`nano_banana_3`/`pro`/`2`/`1`), Imagen, Fal (requires `--allow-fal-upload` / `KNIT_ALLOW_FAL_UPLOAD=1`), Wikimedia, and offline `procedural` perspective/oil-impasto plates, plus zero-token OpenCV/LAB Continuity QA (`--qa-continuity`) and subtle LAB tone harmonization (`--match-tone`).
- **English-Only Subtitles & Multilingual Human TTS (`references/retention_editing_guide.md`):** Subtitles (burned-in captions + `.srt`) default to **English (`"subtitle_lang": "en"`)** even when TTS narration speaks Hindi, Hinglish, or another language (`"narration_lang": "hi"`, per-scene `"subtitle_en"`). Built for **developers & early-stage students** — favor real captures, sharp *"But/Therefore"* hooks, Gear A↔B pacing, and zero-token editing over token-heavy video generation.
- **Audio (`references/audio_vibe_guide.md`):** `"vibe"` (`auto`/`curiosity`/`investigative`/`hype`/`calm`), optional `"audio_ref"` (matches energy/rate/brightness), optional `"music_track"` (vibe-EQ + stereo widening + sidechain ducking).
- **Shapes (`"shape"`):** `circle`, `hex`, `octagon`, `wafer`, `arch`, `pill`, `diamond`, `torn`, `rect` (+ auto-preserved PNG alpha).
- **Transitions:** `split_invert`, `torn_wipe`, `push_left`, `push_up`, `zoom_blur`, `glitch_invert`, `ink_splatter`, `stretch_cut`, `whip_left`, `whip_right`, `flash_white`, `fade`, `cut`.
- **Clip trimming:** `"clip_start"` / `"clip_end"` (seconds) in `marquee_focus`, `media_showcase`, `article_highlight`, `compare_cards` (sequential reader — smooth playback).

## Quality & Dependencies

Requires `ffmpeg`/`ffprobe` on PATH + `opencv-python`, `pillow`, `numpy`, `edge-tts` (optional: `playwright` for `capture_ui.py`). Outputs **BT.709 stereo 48 kHz MP4**, `<output>.srt`, plus `.render_cache/qa_sheet.jpg`, `poster.png`, and `timeline.json`.
