# Knit

An **assistive, low-token, deterministic 30 fps demo & explainer video tool** built for **developers and early-stage students** — compatible with **Claude Code**, **Hermes**, **Codex**, and any Agent Skills CLI. Sharp editing, retention psychology, and calibrated color science beat dumping thousands of tokens into AI video generation.

## Samples (`16:9` Landscape & `9:16` Portrait)

| `16:9` Landscape (`1920×1080`, 30 fps, 46.6 s) | `9:16` Portrait (`1080×1920`, 30 fps, 46.6 s) |
| :---: | :---: |
| <a href="assets/knit_sample_16x9.mp4"><img src="assets/knit_sample_16x9.gif" alt="Knit 16:9 Sample Preview" width="520" /></a> | <a href="assets/knit_sample_9x16.mp4"><img src="assets/knit_sample_9x16.gif" alt="Knit 9:16 Sample Preview" width="164" /></a> |
| **[Watch / download 16:9 MP4 (10.6 MB)](assets/knit_sample_16x9.mp4)** | **[Watch / download 9:16 MP4 (6.1 MB)](assets/knit_sample_9x16.mp4)** |

> Both samples were rendered with Knit's `high_impact` preset, `editorial_noir` color grade, `swiss` font pair, BT.709 stereo 48 kHz AAC audio (−16 LUFS), and word-synced captions.
> Also included: earlier long-form demo **[`assets/knit_demo.mp4`](assets/knit_demo.mp4)** (1080p 30 fps, 73 s, 10.9 MB · [preview GIF](assets/knit_preview.gif)).

Instead of burning 10,000+ tokens writing React/Remotion/AE code, the agent writes a compact ~60-line `storyboard.json`. Knit's local Python scripts handle everything else: **asset extraction**, **Nano Banana image/graphic generation with Head-Tail continuity**, **dynamic font pairing (including unlisted system fonts)**, **live browser/3D capture**, **`edge-tts` / offline narration with behavioral prosody**, **word-highlight captions**, **transitions & diagrams**, **procedural SFX**, **strict preflight validation**, and **`loudnorm` BT.709 MP4 rendering**.

---

## One-Prompt Agent Setup (Claude Code · Antigravity · Hermes · Codex)

Paste this once to any agent with shell access so it installs Knit permanently and verifies dependencies:

> *"Clone `https://github.com/PTejasKr/Knit.git`, run `install.ps1 -InstallDeps` (Windows) or `./install.sh --install-deps` (macOS/Linux), confirm `ffmpeg` and `ffprobe` are on `PATH`, and use the `knit` skill for any future demo/explainer video request."*

## Install

Requires **Python 3.10+** and **`ffmpeg` / `ffprobe`** on `PATH`.

```bash
git clone https://github.com/PTejasKr/Knit.git
cd Knit

# Windows (lean core -> ~/.claude, ~/.gemini/config, ~/.hermes, ~/.codex, ~/.agents)
powershell -ExecutionPolicy Bypass -File install.ps1 -InstallDeps
# Add -WithExtras to also install optional extras/ (AI image gen, OS font learner, LUT grading, Wikimedia)

# macOS / Linux
chmod +x install.sh && ./install.sh --install-deps
# Add --with-extras to also install optional extras/

# Optional extras:
# pip install playwright     # live browser MP4 recording & 3D orbit capture
# pip install google-genai   # Nano Banana / Imagen image generation
```

Re-running `install.ps1` / `install.sh` **preserves your learned `custom_pairings`** inside `modules/fonts.json`.

### Optional Native MCP Tool Server (Zero Extra Deps)
For clients that prefer typed MCP tool calls (`knit_doctor`, `knit_init_project`, `knit_list_styles`, `knit_pair_font`, `knit_validate_storyboard`, `knit_generate_images`, `knit_grade_image`, `knit_render_video`), add [`mcp.json.example`](mcp.json.example) to your MCP client config pointing to `scripts/mcp_server.py`.

## Quick Start

Use one broad entry command (`python scripts/knit.py`) for everything:

```bash
python scripts/knit.py doctor                            # check setup, Hindi shaping, HW, TTS & extras
python scripts/knit.py new my_demo --platform youtube    # scaffold assets/ + storyboard.json
python scripts/knit.py check my_demo                     # fast preflight check (zero render)
python scripts/knit.py render my_demo --preview          # render half-res preview MP4
python scripts/knit.py render examples/sample_storyboard.json out_demo.mp4

python scripts/knit.py voice                             # narration backends & vibe profiles
python scripts/knit.py voice analyze ref_track.mp3       # match pacing/vibe from a reference track
python scripts/knit.py capture http://localhost:3000 my_demo --record
python scripts/knit.py assets ./my_project my_demo --extract-frames

# Optional extras (manual, opt-in only):
python scripts/knit.py extras                            # list installed optional modules
python scripts/knit.py extras images --list-styles       # AI / procedural plates & continuity QA
python scripts/knit.py extras fonts --list               # OS font scanner & dynamic pairing
python scripts/knit.py extras grade --help               # filmic Rec.709 LUT color grading
python scripts/knit.py extras fetch "query" my_demo      # Wikimedia Commons CC images
```

## Workflow

```bash
# 1a. Extract images & keyframes from a project folder
python "<SKILL_DIR>/scripts/extract_assets.py" ./my_project ./my_demo --extract-frames

# 1b. OR (optional extra) generate visual plates manually with Head-Tail continuity + OpenCV/LAB QA
python extras/generate_images.py --storyboard ./my_demo/storyboard.json --qa-continuity --match-tone 0.30

# 1c. OR capture live UI screenshots + walkthrough MP4 (reuses installed Chrome/Edge)
python "<SKILL_DIR>/scripts/capture_ui.py" http://localhost:3000 ./my_demo --record

# 1d. OR orbit a 3D WebGL / CAD viewer (4 angles + 3d_turntable.mp4)
python "<SKILL_DIR>/scripts/capture_ui.py" http://localhost:3000/viewer ./my_demo --orbit --record

# 2. Ask Claude Code / Hermes: "Use knit to write storyboard.json and render ./my_demo"
# 3. Render (auto-generates any image_prompt/visual scenes, resolves dynamic font pairs, snaps scenes to VO)
python "<SKILL_DIR>/scripts/render_video.py" ./my_demo
```

### Key CLI Flags (`scripts/render_video.py`)
- **Workflow & Preflight:** `--doctor` *(env & API-key check)*, `--init <dir>` *(scaffold `assets/` + starter `storyboard.json`)*, `--validate-only` / `--dry-run` *(preflight + runtime estimate, zero render)*
- **Style & Format:** `--preset minimal|funky|high_impact|business`, `--platform youtube|reel|tiktok|x|web` *(sets default aspect: `reel`/`tiktok`→`9:16`, others→`16:9`; warns if storyboard overrides it)*, `--color-grade auto|editorial_noir|warm_documentary|executive_clean|kinetic_pop|golden_cinema|blueprint_lab|none`, `--preview`, `--safe-zones`, `--hw` *(probes encoder with a test frame and falls back to `libx264` with warning if unavailable)*
- **Image / Graphic Failsafes:** `--debug-overlay` *(off by default — procedural images are clean)*, `--require-api-images` *(exit code 4 instead of procedural fallback when no API key is set)*, `--strict-narration` *(exit code 2 if any scene lacks narration while TTS is enabled)*
- **Optional Extras (`extras/` — manually initiated, never auto-run):** Pass `--with-image-gen` (or `--image-engine <backend>`) to opt in to `extras/generate_images.py`; pass `--color-grade <profile>` to opt in to `extras/color_grade.py` (default is `none` — clean neutral Rec.709). See [`extras/README.md`](extras/README.md).
- **Subtitles & Language:** `--narration-lang en|hi|hinglish|es|fr|...`, `--subtitle-lang en|match` *(default `en` — captions & `.srt` stay in **English** even when TTS speaks Hindi, Hinglish, or other languages via per-scene `"subtitle_en"`)*
- **Audio & Safety:** `--tts-engine auto|edge|offline|none` (**fails loudly with exit code 2** if all TTS fails), `--allow-silent-tts`, `--allow-placeholders` (missing media fails with exit code 3 by default), `--lenient`, `--no-tts`, `--no-sfx`

---

## Core Capabilities

- **4 Modular Video Presets (`presets/`) & 7 Addressable Modules (`modules/`):** `minimal`, `funky`, `high_impact`, `business` backed by editable `layouts.json`, `animations.json`, `backdrops.json`, `transitions.json`, `carousels.json`, **`fonts.json`**, and **`color_science.json`** — tweak any rule even after rendering.
- **Filmic Color Science & Unified Grading (`extras/color_grade.py`, `modules/color_science.json`):** Fast LUT-cached Rec.709 grading across renders, live clips, and backdrops — exposure EV, S-curve contrast, filmic toe lift & highlight shoulder roll-off, Kelvin/tint balance, shadow/highlight split-toning, and highlight-safe vibrance (applied *before* captions so text stays razor-sharp).
- **English-Only Subtitles + Multilingual Human-Like TTS:** Spoken narration adapts to Hindi, Hinglish, English, Spanish, French, Japanese, and more with auto-selected neural voices + natural breath/pause prosody, while **burned-in captions & `.srt` stay in English by default** (`"subtitle_en"`).
- **Image / Graphic Generation with Head-Tail Continuity (`extras/generate_images.py`, `presets/visual_styles.json`):**
  - Multi-engine backend: **Nano Banana** (`gemini-nano-banana-3` → `3.1-flash-image` → `3-pro-image-preview` → `2.5-flash-image`), **Imagen 3**, **Fal**, **Wikimedia Commons**, and an offline **procedural atelier** renderer.
  - **Classical art craft baked in:** `1_point`, `2_point`, `3_point_low`, `3_point_high`, `isometric`, and `atmospheric` perspectives; `rembrandt`, `tenebrism`, `golden_side`, `studio_clean`, and `overcast_north` lighting; **8 visual styles** (`oil_classical`, `oil_impasto`, `architectural_ink`, `technical_blueprint`, `editorial_collage`, `dossier_noir`, `minimal_studio`, `kinetic_graphic`) and **7 60-30-10 color harmonies**.
  - **Head-Tail Continuity Engine (`assets/continuity.json`):** Locks a World Bible + canonical subjects; **Shot *N*'s Tail automatically becomes Shot *N+1*'s `head_ref`** with **delta-only prompting** so text never fights reference pixels.
  - **Zero-token OpenCV/LAB QA (`--qa-continuity`) & Tone Harmonizer (`--match-tone`):** Detects exposure/value jumps, color-temp drift, key-light vector flips, horizon jumps, and bottom caption safe-zone clutter.
- **Dynamic Font Pairing & On-The-Fly Learner (`extras/font_pairing.py`, `modules/fonts.json`):**
  - **7 curated built-in pairs:** `swiss`, `editorial`, `brutalist`, `cinema_noir`, `tech_mono`, `retro_poster`, `humanist_calm` — plus **6 kinetic video editing techniques** (tracking, leading, scale ratio, word budget, motion pairing).
  - **Unlisted font support:** Pass any OS-installed or bundled font (`"Georgia"`, `"Georgia+Calibri"`, or `{"name": "brand", "display": "Bodoni MT", "body": "Segoe UI", "save": true}`) — Knit classifies its voice, flags contrast clashes (e.g. competing serifs), synthesizes a complete 7-role pair on the fly, and can save it into `modules/fonts.json` (`custom_pairings`).
  - **10 bundled SIL-OFL fonts** including `Noto Sans Devanagari` fallback for Hindi/Devanagari scripts (all full licenses in [`fonts/LICENSES/`](fonts/LICENSES/)).
- **Aspect-Ratio-First Safe Zones:** Supports `16:9` (`landscape`/`horizontal`), `9:16` (`portrait`/`vertical` — universal TikTok/Reels/Shorts safe box `x:120–780, y:288–1248`), `4:5` (`feed`), and `1:1` (`square`) with `--preview --safe-zones` guides (auto-stripped on final export).
- **11 Scene Templates & 12 Transitions:** `title_echo`, `halftone_dossier`, `article_highlight`, `marquee_focus`, `stat_slam`, `diagram_flow`, `diagram_rays`, `compare_cards`, `tile_slam`, `scramble_text`, `media_showcase` · `split_invert`, `torn_wipe`, `push_left`, `push_up`, `zoom_blur`, `glitch_invert`, `ink_splatter`, `stretch_cut`, `whip_left`, `whip_right`, `flash_white`, `fade` (+ `cut`).
- **Tactile Paper, Cutouts & Live Clips:** Procedural newsprint fiber, **9 cutout shapes** (`circle`, `hex`, `octagon`, `wafer`, `arch`, `pill`, `diamond`, `torn`, `rect`) with contact shadows + PNG alpha preservation, and sequential `.mp4`/`.webm`/`.mov` clip trimming (`clip_start`/`clip_end`).
- **Broadcast Audio, Hardened Validation & QA:** Behavioral prosody (`curiosity`, `investigative`, `hype`, `calm`, `auto`), optional `"audio_ref"` vibe matching, `"music_track"` sidechain ducking, word-boundary captions, **−16 LUFS two-pass `loudnorm`** (peaks capped at −2 dB), BT.709 stereo 48 kHz AAC, `.srt` sidecar, typo-hinting strict preflight validator, plus `qa_sheet.jpg`, `poster.png`, and `timeline.json`.

---

## Documentation

- [`SKILL.md`](SKILL.md) — Compact agent schema & workflow
- [`references/retention_editing_guide.md`](references/retention_editing_guide.md) — Non-AI storytelling, 3-sec hooks, Zeigarnik retention loops, pacing, English-only subtitle rule & low-token dev/student mission
- [`references/visual_craft_guide.md`](references/visual_craft_guide.md) — Vanishing points, oil painting physics & Head-Tail continuity
- [`references/typography_guide.md`](references/typography_guide.md) — Font pairing rules, video editing techniques & unlisted-font learning
- [`references/storyboard_guide.md`](references/storyboard_guide.md) — 6-beat storytelling arc
- [`references/audio_vibe_guide.md`](references/audio_vibe_guide.md) — Prosody, affect & music ducking
- [`references/capture_guide.md`](references/capture_guide.md) — Live UI & 3D orbit capture (Browser MCP friendly)
- [`references/presets_guide.md`](references/presets_guide.md) — Video presets & intake guide

## Network, API Keys & Privacy

Some optional backends send prompts, text, or reference images to external services:

- **`extras/generate_images.py`:** Reads `GEMINI_API_KEY` / `GOOGLE_API_KEY` (Google Gemini Nano Banana / Imagen via `google-genai`) or `FAL_KEY` (sends prompts to `https://fal.run/<model_id>` — **blocked by default** until you pass `--allow-fal-upload`, set `KNIT_ALLOW_FAL_UPLOAD=1`, or confirm interactively). `--engine wikimedia` queries Wikimedia Commons. In `--engine auto`, Knit picks Gemini if a Gemini key is set, else Fal if `FAL_KEY` is set (requiring upload confirmation), else the local offline `procedural` renderer. Pass `--image-engine procedural` (or unset keys) to keep image generation 100% local. Remote backends require your own API keys and internet access.
- **Narration (`edge-tts`):** Default `--tts-engine auto` sends narration text to Microsoft's speech service over the internet, falling back to local OS speech (Windows SAPI, macOS `say`, Linux `espeak-ng`/`espeak`) if unreachable. Pass `--tts-engine offline` or `--no-tts` to stay offline.

## Known Behavior & Limitations

- **Upgrade note — `image_prompt` is opt-in:** After moving optional modules into `extras/`, scenes with `image_prompt`/`visual` warn and render without generating an image unless you pass `--with-image-gen` (or `--image-engine <backend>`), or run `python extras/generate_images.py --storyboard <path>` directly.
- **Missing or empty narration (warns by default, exits `0`):** Scenes without a `narration` key or with `narration: ""` emit a warning even under `--no-tts` and render as a silent hold. Pass `--strict-narration` (or `--strict`) to fail with exit code **`2`**.
- **Draft `ASSET SLOT` placeholders (warns by default, exits `0`):** Media-backed scenes (`title_echo`, `halftone_dossier`, `article_highlight`, `marquee_focus`, `media_showcase`) with no `image`, `clip`, `image_prompt`, or `visual` emit a warning and render an `ASSET SLOT / place in assets/` placeholder graphic for draft previews. Pass `--no-placeholders` (or `--strict`) to fail with exit code **`3`**. (A *referenced* image/clip that is missing or corrupt already fails with exit code `3` unless `--allow-placeholders` is passed.)
- **Long narration (warns, exits `0`):** Over 65 words in one scene or 220 words total prints a warning with the estimated runtime (~150 WPM) while still completing. Set `"max_duration": <seconds>` in `storyboard.json` to turn overruns into a hard validation error.
- **Hindi / Devanagari text & highlights:** `Noto Sans Devanagari` is bundled for glyph coverage (no `?` tofu boxes). Complex conjunct and *matra* shaping requires Pillow built with `libraqm` / HarfBuzz (`PIL.features.check("raqm")`); when unavailable, Knit emits a warning. Note that `article_highlight` strips Devanagari dandas (`।`, `॥`) when matching highlight words, and burned-in captions use **karaoke word-by-word highlighting** (so only the currently spoken word sits inside the active pill — a neighboring word like `है।` naturally sits outside `परीक्षण`'s pill).
- **Platform TTS untested paths:** The Linux `espeak-ng`/`espeak` fallback and remote `generate_images.py` backends (`nano_banana`, `imagen`, `fal`) were not exercised in offline/keyless test runs.
- **Unofficial `edge-tts` endpoint:** Default cloud narration uses `edge-tts`, which calls Microsoft Edge's read-aloud endpoint (not a formally documented public API). Use `--tts-engine offline` for fully local speech (`Windows SAPI`, macOS `say`, or Linux `espeak-ng`/`espeak`).
- **Wikimedia attribution:** `extras/fetch_images.py` saves license & source metadata into `assets/credits.json`, but Knit does **not** automatically burn credit text onto video frames — add required attribution in an end card or video description.
- **Emoji & unsupported scripts:** None of the 10 bundled fonts include emoji, Arabic, CJK, Japanese, Korean, or Thai glyphs; `validate_storyboard()` warns before render so they don't appear silently as blank boxes.
- **Optional strict flags for CI/batch:** Pass `--strict` (enables `--strict-narration` exit `2`, `--no-placeholders` exit `3`, and `--require-api-images` exit `4` together), or enable each individually when you want zero silent holds, zero draft `ASSET SLOT` placeholders, and zero offline procedural fallbacks (debug tag is off unless `--debug-overlay` is passed).

## Tests

```bash
python -m unittest discover -s tests -v
```

## License

Code is licensed under the **Apache License 2.0** — see [LICENSE](LICENSE) and [NOTICE](NOTICE). Commercial use, closed-source integration, and redistribution are permitted with attribution and notice of changes.

Bundled fonts in `fonts/` remain under their own **SIL Open Font License 1.1** texts in [`fonts/LICENSES/`](fonts/LICENSES/). External runtime tools (`ffmpeg`, `edge-tts`) retain their respective upstream licenses and are not bundled here.
