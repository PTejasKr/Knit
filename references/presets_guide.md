# Knit — Presets & Ask-First Intake Guide

Before generating a video (if the user hasn't specified a style), ask **one compact question** covering:
1. **Preset:** `minimal` · `funky` · `high_impact` · `business`
2. **Assets:** project folder / Browser MCP / 3D orbit / free web images (`fetch_images.py`)
3. **Platform:** `youtube` (16:9) · `reel` / `tiktok` (9:16) · `x` (16:9 capped) · `web`

## The 4 Built-In Slots (`presets/*.json`)

| Preset | Vibe | Typography | Motion & Feel | Default Shapes | Default Transitions |
|---|---|---|---|---|---|
| **`minimal`** | `calm` | `editorial` (`Playfair` + `Inter`) | Airy spacing, lesser text (≤4 caption words), no grain/border, smooth drift | `circle`, `arch`, `rect` | `fade`, `zoom_blur`, `push_up` |
| **`funky`** | `hype` | `brutalist` (`Syne` + `Anton`) | Tall bold punch, **micro-wiggle & sudden freeze/zoom breaks**, 3-word pop pills | `wafer`, `diamond`, `pill`, `circle` | `whip_left`, `whip_right`, `glitch_invert`, `ink_splatter` |
| **`high_impact`** | `investigative` | `swiss` (`Space Grotesk` + `Anton` + `Unifraktur`) | Dark slams, halftone & torn-paper rims, high-contrast active pills | `torn`, `hex`, `arch`, `wafer` | `split_invert`, `torn_wipe`, `glitch_invert`, `stretch_cut` |
| **`business`** | `calm` | `editorial` (`Playfair` + `Inter` + `#2563EB`) | Executive grid, crisp framing, measured tone, zero gimmicks/wiggle | `rect`, `arch`, `octagon` | `push_left`, `fade`, `zoom_blur` |

Explicit keys in `storyboard.json` (like `accent`, `aspect`, `font_pair`, `shape`, `transition`, `clip_start`, `clip_end`) always override the preset.

## Handling Long (2–3 Page) Prompts With Least Tokens
1. **Compress, never echo:** Distill the prompt into a 4–8 line scene outline (Hook → Stakes → Flow → Proof → Payoff).
2. **Optional 1-shot genre check:** If the niche is unfamiliar, run *one* quick web search for top current hooks/pacing in that genre — spend tokens on structure, never boilerplate.
3. **Optional free web images:** Use `python "<SKILL_DIR>/scripts/fetch_images.py" "<query>" "<video_dir>" --count 3` (Wikimedia Commons CC/PD, saves attribution to `assets/credits.json`).
