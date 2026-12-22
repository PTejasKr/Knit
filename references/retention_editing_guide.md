# Knit — Human Retention Psychology, Editing Flow & Low-Token Craft Guide

> **Mission:** Knit is an **assistive demo-video tool for developers and early-stage students** — not a commercial ad factory. **Sharp editing, honest clarity, and human pacing always beat dumping thousands of tokens into video generation.**

---

## 1. English-Only Subtitles + Human-Speaking Multilingual TTS

By default, **subtitles (burned-in captions + `.srt` sidecar) are ALWAYS in English** (`"subtitle_lang": "en"`), regardless of whether narration is spoken in **English, Hindi, Hinglish, Spanish, French, Japanese**, or any other language!

```json
{
  "narration_lang": "hi",
  "subtitle_lang": "en",
  "scenes": [
    {
      "type": "title_echo",
      "image": "demo.png",
      "title": "Zero-Config Search",
      "narration": "ज़्यादातर सर्च टूल्स हर रो को स्कैन करते हैं। यह अठानवे प्रतिशत छोड़ देता है।",
      "subtitle_en": "Most search tools scan every row. This skips ninety-eight percent."
    }
  ]
}
```

### Rules for Real Human-Speaking TTS
- **Write for the ear, not the eye:** short spoken sentences, contractions (*"it's"*, *"doesn't"*, *"here's"*), plain numbers, zero marketing fluff.
- **Breathe with punctuation:** commas create ~180 ms micro-pauses; periods/em-dashes anchor ~280–420 ms cognitive pauses so students actually absorb technical ideas.
- **Match vocal prosody to the beat** (handled automatically by `audio_vibe.py`): faster & brighter on the Hook, slower & grounded on Diagrams (`Cognitive Load Theory`), deliberate pause before Proof/Stats (`Zeigarnik` anticipation).
- **Opt-out only if explicitly requested:** `"subtitle_lang": "match"` switches captions back to the spoken language.

---

## 2. Lessons From Non-AI Filmmaking & Great Educational Videos

Distilled from documentary film editing, *Veritasium*, *3Blue1Brown*, and *Fireship*:

### A. Initializing the Hook (First 3 Seconds — Zero Warm-Up)
- **Never open with:** *"Hi everyone"*, *"Hello guys"*, *"Welcome back"*, *"In this video"*, or *"Today I'll show you..."*.
- **Open *in media res* with one of four triggers:**
  1. **Broken Assumption:** *"Everyone assumes caching fixes latency. Until it doubles it."*
  2. **Concrete Failure / Pain:** *"My app froze with fifty users. One missing index killed the whole thread."*
  3. **Visual Surprise:** Show the before/after frame immediately, then ask *"Why did this finish in 12 ms?"*
  4. **Stakes Question:** *"What happens if you strip ninety percent of the code out of a search engine?"*

### B. Retention Psychology & Verbal Loops
- **Zeigarnik Open Loops:** Open a question at the end of Beat 1–2 (*"Here's what actually broke..."*) and hold the answer until Beat 4. The brain stays tuned to close unfinished loops.
- **"But / Therefore" Causality (never *"and then"* lists):**
  - *Weak:* "First we added Postgres, **and then** we added Redis, **and then** we built a dashboard."
  - *Strong:* "We stored everything in Postgres, **but** live queries stalled at 800 ms. **Therefore**, we moved hot keys into memory — **which created** a sync bug."
- **Dual Coding & Cognitive Load:** The screen *shows the mechanism* (screenshot, diagram, clip); the voice *explains the insight*. Never read slides verbatim.
- **Pattern Interrupts Every 3–5 Seconds:** Alternate **Gear A** (fast kinetic slams, visual proof) ↔ **Gear B** (calm `diagram_flow` / `diagram_rays` breathing room) and vary backdrop (`dark` ↔ `paper`). Never stack 3 identical scene types in a row!
- **Peak-End Rule & Callback:** End by tying straight back to the opening hook's question with one memorable takeaway + next step for a student or developer builder.

### C. Pacing & Flow Rhythm
| Beat | Length | Gear | WPM Feel | Transition |
|---|---|---|---|---|
| 1. Hook | 3–5 s | A (Kinetic) | Brisk (+4% to +8%) | `cut` |
| 2. Problem / Stakes | 4–6 s | A (Proof) | Grounded (-2%) | `split_invert` / `whip_left` |
| 3. First Principles | 7–10 s | B (Calm diagram) | Measured (-4%, +pause) | `push_left` / `fade` |
| 4. Mechanism / Build | 7–10 s | B → A | Clear, building tension | `zoom_blur` / `glitch_invert` |
| 5. Proof / Result | 5–8 s | A (Numbers/UI) | Crisp & decisive | `stretch_cut` / `ink_splatter` |
| 6. Callback & Close | 3–5 s | A (Calm resolve) | Warm slow landing | `fade` / `split_invert` |

---

## 3. Professional Color Science (`modules/color_science.json`, `scripts/color_grade.py`)

Unify animated renders, live UI captures, photos, and backdrops into **one graded world** instead of mismatched pasted assets:
- **Filmic Toe Lift & Highlight Shoulder:** Prevents crushed black shadows and clipped white UI blowouts.
- **Split-Toning Separation:** Cool shadow anchor (slate/navy) vs. warm highlight key (amber/paper) gives effortless depth.
- **Protected Vibrance:** Lifts muted tones without turning skin or accent pills radioactive neon.
- **Profiles (`--color-grade` / `"color_grade"`):** `auto` (preset-matched), `editorial_noir`, `warm_documentary`, `executive_clean`, `kinetic_pop`, `golden_cinema`, `blueprint_lab`, `neutral`.

---

## 4. Token-Discipline Ideology (Edit First, Generate Last)

1. **Real assets first:** screenshots, terminal recordings, project UI (`capture_ui.py`), local clips (`extract_assets.py`), CC photos (`fetch_images.py`).
2. **Deterministic motion & grading second:** transitions, diagrams, typography, and `color_grade.py` cost **0 LLM tokens** and stay reproducible.
3. **AI image generation last:** call `generate_images.py` *only* for conceptual scenes a real screenshot cannot show — and always lock Head-Tail continuity so you don't burn retries fixing drift!
