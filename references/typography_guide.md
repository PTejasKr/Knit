# Knit — Font Pairing & Kinetic Typography Guide

How Knit pairs typefaces, classifies **unlisted user-requested fonts**, synthesizes balanced pairs on the fly, and applies proven video-editing typography rules (`modules/fonts.json` + `scripts/font_pairing.py`).

---

## 1. Core Pairing Principle: **Contrast, Never Conflict**

Every strong font pair balances **one loud voice** (Display / Impact) with **one calm workhorse** (Body / Captions) plus **one structural voice** (Tabular Mono for HUD tags, stats, and timestamps).

| Axis | Good Contrast | Conflict (Avoid) |
|---|---|---|
| **Classification** | High-contrast serif (`Playfair`, `Georgia`, `Bodoni`) + neo-grotesk (`Inter`, `Helvetica`) | Two similar serifs (`Georgia` + `Times New Roman`) |
| **Width & Proportion** | Tall condensed (`Anton`, `Bebas`, `Oswald`) + wide/open sans (`Inter`, `Space Grotesk`) | Two competing condensed display faces |
| **Expressiveness** | Quirky/blackletter/script display + quiet utilitarian body | Script + Blackletter + Expressive display in one frame |
| **Weight & Scale** | Display **2.4×–3.5×** larger than body/captions | Headline only 1.2× larger than body |

---

## 2. Built-In Curated Pairs (`modules/fonts.json`)

| Name | Feel / Best For | Display | Impact | Body | Mono | Editing Technique |
|---|---|---|---|---|---|---|
| `swiss` *(default)* | Tech, AI, explainers | `Space Grotesk` | `Anton` | `Inter` | `JetBrains Mono` | `kinetic_impact` |
| `editorial` | Finance, research, business | `Playfair Display` | `Bebas Neue` | `Inter` | `Space Mono` | `editorial_authority` |
| `brutalist` | Funky, launches, Reels | `Syne` | `Anton` | `Inter` | `Space Mono` | `brutalist_poster` |
| `cinema_noir` | Dossiers, security, docs | `Playfair Display` | `Bebas Neue` | `Inter` | `JetBrains Mono` | `cinema_noir` |
| `tech_mono` | Dev tools, physics, CLI | `JetBrains Mono` | `Anton` | `Inter` | `Space Mono` | `technical_precision` |
| `retro_poster` | Sports, announcements | `Anton` | `Bebas Neue` | `Space Grotesk` | `Space Mono` | `kinetic_impact` |
| `humanist_calm` | Minimal, tutorials | `Space Grotesk` | `Bebas Neue` | `Inter` | `Space Mono` | `minimal_calm` |

---

## 3. Video Editing Typography Rules (`editing_techniques`)

- **Tighten display, loosen micro-labels:** Giant uppercase headers track at **`-0.02em` to `-0.04em`**; small mono badges/kickers track at **`+0.06em` to `+0.14em`**.
- **Leading shrinks with scale:** Giant slam lines sit tight (`0.92–1.06`); narration body/subtitles breathe (`1.24–1.40`).
- **Tabular monospace for changing numbers/HUD:** Prevents horizontal jitter during countdowns, timestamps, and `scramble_text` decode hits.
- **Word budget per beat:** Hero slams **≤ 4 words**; editorial headlines **≤ 6 words**; caption pills **4–6 words** (≤ 38 chars).
- **Motion follows typeface voice:**
  - `condensed_impact` / `expressive_display` → `snap_spring_slam` / `whip_freeze_punch`
  - `serif_editorial` / `blackletter` → `masked_baseline_rise` / `slow_reveal_invert`
  - `mono` → `scramble_decode_lock`
  - `geometric_sans` / `script_display` → `soft_fade_drift`

---

## 4. Using Unlisted Fonts & Learning New Pairs On The Fly

Knit automatically scans both `<SKILL_DIR>/fonts/` and installed OS fonts (Windows, macOS, Linux), classifies any unlisted font using `font_taxonomy`, picks harmonious partner roles via `pairing_rules`, flags any contrast clash, and can **save the new pair into `modules/fonts.json` (`custom_pairings`)** for reuse!

### In `storyboard.json`
```json
// 1. Single unlisted font — Knit builds a balanced pair around it automatically
{ "font_pair": "Georgia" }

// 2. Two-font shorthand ("Display+Body") — checked for contrast conflicts
{ "font_pair": "Oswald+Inter" }

// 3. Explicit role dict (and optionally persist it under a reusable name!)
{
  "font_pair": {
    "name": "luxury_serif",
    "display": "Bodoni MT",
    "body": "Segoe UI",
    "mono": "Consolas",
    "save": true
  }
}
```

### Standalone CLI (`scripts/font_pairing.py`)
```bash
# List all built-in + learned custom pairs & editing rules
python "<SKILL_DIR>/scripts/font_pairing.py" --list

# Classify any unlisted font and see its recommended partner roles & OS path
python "<SKILL_DIR>/scripts/font_pairing.py" --classify "Georgia"

# Synthesize a pair on the fly (and optionally save it into modules/fonts.json!)
python "<SKILL_DIR>/scripts/font_pairing.py" --pair "Georgia+Calibri" --name "corp_editorial" --save --verify

# Inspect available bundled + installed system fonts
python "<SKILL_DIR>/scripts/font_pairing.py" --scan-local
```
