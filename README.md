# Knit

Basically a better video generator skill for AI CLIs & MCPs — fast, low-token, deterministic **30 fps** demo & explainer MP4s for **Claude Code**, **Hermes**, **Codex**, and any Agent Skills CLI.

<p align="center">
  <a href="assets/knit_demo.mp4">
    <img src="assets/knit_preview.gif" alt="Knit Demo Preview" width="100%" />
  </a>
</p>

> **[Watch / download the full 1080p 30 fps narrated demo (`assets/knit_demo.mp4`, 73 s, 10.9 MB)](assets/knit_demo.mp4)** — generated entirely by Knit itself.

Instead of burning 10,000+ tokens generating React/Remotion/AE code, the agent writes a compact ~60-line `storyboard.json` and Knit's local Python scripts handle everything else: asset extraction, live browser/3D capture, `edge-tts` narration, word-highlight captions, transitions, diagrams, procedural SFX, and `loudnorm` MP4 rendering.

## Install

Requires **Python 3.10+** and **`ffmpeg` / `ffprobe`** on `PATH`.

```bash
git clone https://github.com/PTejasKr/Knit.git
cd Knit
pip install -r requirements.txt
# Optional (only for capture_ui.py recording & 3D orbit):
# pip install playwright

# Windows (installs to ~/.claude, ~/.hermes, ~/.codex, ~/.agents)
powershell -ExecutionPolicy Bypass -File install.ps1

# macOS / Linux
chmod +x install.sh && ./install.sh
```

## Quick Test

```bash
python scripts/render_video.py examples/sample_storyboard.json out_demo.mp4
```

## Workflow

```bash
# 1a. Extract images & keyframes from a project folder
python "<SKILL_DIR>/scripts/extract_assets.py" ./my_project ./my_demo --extract-frames

# 1b. OR capture live UI screenshots + walkthrough MP4 (reuses installed Chrome/Edge)
python "<SKILL_DIR>/scripts/capture_ui.py" http://localhost:3000 ./my_demo --record

# 1c. OR orbit a 3D WebGL / CAD viewer (4 angles + 3d_turntable.mp4)
python "<SKILL_DIR>/scripts/capture_ui.py" http://localhost:3000/viewer ./my_demo --orbit --record

# 2. Ask Claude Code / Hermes: "Use knit to write storyboard.json and render ./my_demo"
# 3. Render (auto-sizes each scene to voiceover; supports .png/.jpg/.webp and live .mp4/.webm clips)
python "<SKILL_DIR>/scripts/render_video.py" ./my_demo
```

Flags: `--preview` (fast 540p draft), `--tts-engine auto|edge|offline|none` (auto tries `edge-tts`, then local OS speech: SAPI / `say` / `espeak-ng`; **fails loudly with exit code 2 by default** if TTS fails), `--allow-silent-tts`, `--allow-placeholders` (missing media fails with exit code 3 by default), `--lenient` (warn instead of failing on unknown templates/transitions/font_pair), `--no-tts` (silent timing check), `--no-sfx` (voiceover only).

## Tests & Font Licenses

```bash
python -m unittest discover -s tests -v
```
All 9 bundled Google Fonts ship with their full official SIL Open Font License 1.1 texts under [`fonts/LICENSES/`](fonts/LICENSES/).

## Features

- **4 Modular Video Presets (`presets/`) & 5 Addressable Modules (`modules/`):** `minimal`, `funky`, `high_impact`, `business` presets backed by editable `modules/layouts.json`, `animations.json`, `backdrops.json`, `transitions.json`, and `carousels.json` — tweak any rule even after rendering
- **Aspect-Ratio-First Safe Zones:** Asks **landscape (`16:9`) / portrait (`9:16`) / `4:5` / `1:1`** first; enforces universal TikTok/Reels/Shorts safe box (`x:120–780, y:288–1248` with dialogue at `y=0.585`) plus `--preview --safe-zones` debug guides (auto-stripped on final export!)
- **11 Scene Templates & 12 Transitions:** `title_echo`, `halftone_dossier`, `article_highlight`, `marquee_focus`, `stat_slam`, `diagram_flow`, `diagram_rays`, `compare_cards`, `tile_slam`, `scramble_text`, `media_showcase` · `split_invert`, `torn_wipe`, `push_left`, `push_up`, `zoom_blur`, `glitch_invert`, `ink_splatter`, `stretch_cut`, `whip_left`, `whip_right`, `flash_white`, `fade` (+ `cut`)
- **Platform Exports & Broadcast Delivery:** `--platform youtube|reel|tiktok|x|web`, optional `--hw` GPU encode, explicit **BT.709** color tags, `16:9`/`9:16`/`1:1`/`4:5`, sequential clip reader with `"clip_start"`/`"clip_end"` trimming, **stereo 48 kHz** mix + **two-pass `loudnorm`** (−16 LUFS), and auto **`.srt` sidecar** export
- **Bundled Poster Font Pairings (SIL OFL):** `swiss`, `editorial`, `brutalist` (`Space Grotesk`, `Anton`, `Inter`, `Playfair Display`, `Bebas Neue`, `Syne`, `JetBrains Mono`, `Space Mono`, `UnifrakturMaguntia`)
- **Tactile Paper, Shapes & Framing:** Procedural warm newsprint fiber texture, **9 cutout shapes** (`circle`, `hex`, `octagon`, `wafer`, `arch`, `pill`, `diamond`, `torn`, `rect`) with contact shadows + auto-preserved PNG alpha silhouettes, optional Wikimedia Commons CC image fetcher (`scripts/fetch_images.py`), halftone dots, and unobscured poster-safe headlines
- **Live Video Clip Support:** Drop `.mp4` / `.webm` / `.mov` UI recordings or 3D turntables right into `assets/` and reference them with `"clip"` or `"image"`
- **Broadcast Audio, Vibe & QA:** Behavioral prosody modulation (`curiosity`, `investigative`, `hype`, `calm`, `auto`) via per-beat rate/pitch/pauses, optional `"audio_ref"` acoustic vibe matching, optional `"music_track"` vibe-EQ + sidechain ducking, neural `WordBoundary` captions, frame-snapped cuts, `loudnorm` (−16 LUFS), plus auto `qa_sheet.jpg`, `poster.png`, and `timeline.json`
- **Browser MCP Friendly:** Works natively alongside Playwright / Chrome DevTools / Puppeteer MCPs (see [`references/capture_guide.md`](references/capture_guide.md))

See [`SKILL.md`](SKILL.md) for the compact schema and [`references/storyboard_guide.md`](references/storyboard_guide.md) for the 6-beat storytelling guide.

## License

Code is licensed under the **Apache License 2.0** — see [LICENSE](LICENSE) and [NOTICE](NOTICE). Commercial use, closed-source integration, and redistribution are permitted with attribution and notice of changes.

Bundled fonts in `fonts/` remain under their own **SIL Open Font License 1.1** texts in [`fonts/LICENSES/`](fonts/LICENSES/). External runtime tools (`ffmpeg`, `edge-tts`) retain their respective upstream licenses and are not bundled here.
