# Knit — Storyboard & Veritasium Narration Guide

Use this 6-beat arc (inspired by *"Stealth is so much weirder than I thought..."*) to turn any product/project demo into a tight 35–75 second story.

## 6-Beat Demo Arc

| Beat | Target Length | Recommended Scene Type | Transition In | Narration Goal |
|---|---|---|---|---|
| 1. **Paradox Hook** | 3–5 s | `title_echo` or `scramble_text` | `cut` | Open with a surprising contrast or broken assumption — never "Hi, today I'll show..." |
| 2. **Stakes / Proof** | 3–5 s | `halftone_dossier` or `article_highlight` | `split_invert` | Show the real-world cost/friction using a screenshot or headline with highlighter sweep. |
| 3. **First Principles** | 6–9 s | `diagram_flow` (`paper` or `blueprint`) | `whip_left` | Strip the problem to 3–4 simple nodes/steps so anyone instantly grasps the mechanism. |
| 4. **The Mechanism** | 6–10 s | `diagram_rays` | `glitch_invert` | Visual "aha" — contrast the naive approach vs your architecture side-by-side. |
| 5. **Proof & Numbers** | 5–8 s | `compare_cards` → `stat_slam` | `ink_splatter` / `stretch_cut` | Show real before/after screenshots with giant overlay stats, then slam the headline metric. |
| 6. **Twist & Callback** | 3–5 s | `marquee_focus` or `tile_slam` | `split_invert` | Tie back to Beat 1's opening idea with one memorable takeaway + crisp CTA. |

## Narration Craft (Low Word Count, High Pull)

- **Start in the middle:** *"Everyone assumes X makes it fast. It doesn't."*
- **Speak in concrete images:** *"instead of scanning ten thousand rows"* beats *"high-throughput optimization"*.
- **Use curiosity gaps between beats:** End Beat 2 with *"Here's what actually happens."* End Beat 4 with *"Which creates an even bigger problem."*
- **Tight pacing:** ~145–165 WPM (`voice_rate: "+8%"`). Cut adjectives and fluff.
- **Proofread captions:** `render_video.py` burns word-synced captions straight from `narration`, so spell acronyms phonetically only if needed — or keep text clean and verify.

## Palette Pairings

- **Tech / AI / Performance:** default `accent: "green"` (`#76B900`) + `font_pair: "swiss"` + `paper` flowcharts
- **Security / Bug / Breakdown:** `accent: "red"` (`#CC222A`) + `font_pair: "brutalist"` + `halftone_dossier`
- **Finance / Research / News:** `accent: "amber"` (`#F5A623`) + `font_pair: "editorial"` + `article_highlight`
- **Developer Tool / Physics:** `accent: "cyan"` (`#29B6F6`) + `font_pair: "swiss"` + `blueprint` diagrams

## Bundled Poster Font Pairings (Free SIL OFL Google Fonts)

All fonts ship in `<SKILL_DIR>/fonts/` — zero OS install required:
- **`swiss` *(default)*:** `Space Grotesk Bold` (display) · `Anton` (giant stats) · `Inter` (body/captions) · `JetBrains Mono` (HUD/decode) · `UnifrakturMaguntia` (gothic dossier)
- **`editorial`:** `Playfair Display ExtraBold` (display) · `Bebas Neue` (stats) · `Inter` (body/captions) · `Space Mono` (metadata)
- **`brutalist`:** `Syne ExtraBold` (display) · `Anton` (stats) · `Inter` (body/captions) · `Space Mono` (metadata)
