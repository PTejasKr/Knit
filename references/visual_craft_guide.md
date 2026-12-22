# Knit — Visual Craft, Perspective, Oil Painting & Head-Tail Continuity Guide

Grounded in classical drafting, **linear & atmospheric perspective**, **Renaissance/Dutch oil painting physics**, **3-value notan graphic design**, and **Head-Tail keyframe continuity** — the deterministic layer that stops AI image sequences from drifting or breaking across cuts.

---

## 1. Head-Tail Logic (Why AI Sequences Fall Apart — and How We Lock Them)

Multi-shot AI image sequences fail in 6 predictable ways:
1. **Identity / Wardrobe / Prop drift** between shots.
2. **Horizon / Vanishing-Point jump** (camera flips from worm's-eye to eye-level with no reason).
3. **Key-Light vector flip** (shadows switch from left to right between head and tail).
4. **Value Key & Color Temperature drift** (cool twilight suddenly becomes warm noon).
5. **Motion / Line-of-Action break** (subject exits right, enters facing left).
6. **Framing & Safe-Zone collision** (heads cropped at top; focal detail buried under Knit captions).

### The Contract (`assets/continuity.json`)
- **Anchor (`role: "anchor"`):** Canonical master plate locking subject look, props, environment, horizon ratio, and key light.
- **Head (`role: "head"`):** Locks state at $T = 0$.
- **Tail (`role: "tail"`):** Locks destination state at $T = \text{end}$.
- **Continuity Hand-Off:** **Shot *N*'s Tail automatically becomes Shot *N+1*'s `head_ref`** passed directly to Nano Banana's multi-image input.
- **Bridge (`role: "bridge"`):** Receives **both** `head_ref` and `tail_ref` images.
- **Delta-Only Prompting:** When references are attached, send **locked invariants** concisely + **only the behavioral/camera delta** — never re-describe the whole world (which fights the reference pixels).

### Automated OpenCV/LAB Continuity QA (`--qa-continuity`)
| Check | Metric | Threshold |
|---|---|---|
| Exposure / Value Key | LAB `L*` mean drift | ≤ 18.0 |
| Color Temp / Palette | LAB `a*, b*` chromatic centroid drift | ≤ 16.0 |
| Key-Light Vector | Luminance gradient angle diff | ≤ 55° |
| Horizon / Structure | Edge-energy horizon band shift | ≤ 14% of height |
| Caption Safe Zone | Bottom 18% (16:9) / 24% (9:16) edge clutter | ≤ 0.42 |

Optional subtle **LAB tone harmonization** (`--match-tone 0.30`) gently aligns tail exposure/white-balance toward its head frame without smearing brushwork.

---

## 2. Perspective & Vanishing Points

- **Horizon Line = Eye Level:** Low (`0.22`) = monumental/heroic · Level (`0.45–0.50`) = documentary · High (`0.78`) = strategic overview.
- **1-Point:** Single VP on the horizon, frontal planes parallel to frame — axial reveals & corridors.
- **2-Point:** Two widely spaced VPs on one shared horizon (~60° cone of vision prevents fish-eye); plumb verticals.
- **3-Point:** Adds zenith (`3_point_low`) or nadir (`3_point_high`) VP so verticals converge naturally.
- **Isometric:** Zero convergence, parallel 30° axes — engineering cutaways & technical explainers.
- **Atmospheric:** Depth via value compression, contrast drop, chroma desaturation, soft/lost background edges, warm foreground / cool background.

---

## 3. Oil Painting Physics (Eliminating "Plastic AI Slop")

- **Imprimatura:** Warm mid-value toned ground before painting.
- **Grisaille Underpainting:** Lock the **3-value notan** before introducing hue.
- **Fat-Over-Lean & Thin-Darks / Thick-Lights:** Thin transparent shadows, buttery impasto highlights strictly on focal lit peaks.
- **Temperature Shift:** Warm light → cool shadow; cool overcast light → warm shadow (never pure black/white shading).
- **Edge Hierarchy:** Only 10–15% crisp edges at the focal point; lost edges merge shadow masses into background.

---

## 4. Multi-Engine Backends (`scripts/generate_images.py`)

| Engine | Model / Source | Key Required | Best Use |
|---|---|---|---|
| `nano_banana` *(auto default if key set)* | `gemini-nano-banana-3` → `gemini-3.1-flash-image` → `gemini-3-pro-image-preview` → `gemini-2.5-flash-image` | `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Best consistency, multi-ref Head-Tail conditioning, native transparency |
| `imagen` | `imagen-3.0-generate-002` | `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Standalone photoreal stills |
| `fal` | `fal-ai/nano-banana` (REST, stdlib) | `FAL_KEY` | Hosted alternative |
| `wikimedia` | CC/PD search (reuses `fetch_images.py`) | None | Documentary photos |
| `procedural` | Built-in Python/Pillow/OpenCV atelier engine | None (offline) | Perspective studies, oil/ink/blueprint plates, offline Head-Tail QA |
