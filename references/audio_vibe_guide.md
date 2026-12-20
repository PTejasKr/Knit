# Knit — Behavioral Audio Vibe & Track Remix Guide

Grounded in **affective computing & behavioral audio psychology** — the **Circumplex Model of Affect** (Valence × Arousal, as annotated in **RAVDESS** and **MSP-Podcast**), **Cognitive Load Theory** (processing pauses), and **Zeigarnik micro-pauses** (anticipation before reveals).

Zero heavy ML downloads required — `scripts/audio_vibe.py` extracts real acoustic features (`RMS dB`, `spectral centroid` brightness, `ZCR`, estimated `BPM`, `pause ratio`) using `ffmpeg` + `numpy`.

## Vibe Presets (`"vibe"`)

| Vibe | Best For | Voice Prosody Arc | Procedural Bed | Track EQ Adaptation |
|---|---|---|---|---|
| `curiosity` | Explainers, tech demos (Veritasium) | Warm `+6%`, slight hook lift (`+2Hz`), `0.24s` tail | Warm A-open ambient (84 BPM) | Gentle 4.2 kHz lowpass + 1.8 kHz vocal pocket |
| `investigative` | Dark dossiers, teardowns | Measured `+2%`, lower authority F0 (`-3Hz`) | D-minor pulsing drone (72 BPM) | Dark 2.4 kHz lowpass + bass lift + vocal pocket |
| `hype` | Product launches, fast reels | Brisk `+14%`, bright lift (`+2Hz`), tight `0.12s` tail | G-power rhythmic pulse (118 BPM) | 5 kHz air boost + 1.9 kHz vocal pocket |
| `calm` | Tutorials, walkthroughs | Clear `-4%`, generous `0.34s` working-memory pause | Soft C-major pad (62 BPM) | Smooth 3 kHz warmth + vocal pocket |

Set `"vibe": "auto"` *(default)* to auto-detect from `audio_ref` or storyboard scenes/accent.

## Per-Beat Prosody Modulation
Every video varies vocal delivery instead of reading flatly:
- **Hook (scene 1):** `+3%` rate, `+2 Hz` lift (orienting response)
- **Problem / Tension (`halftone_dossier`, `scramble_text`):** `-4%` rate, `-2 Hz` pitch (trust & gravity)
- **Diagrams (`diagram_flow`, `diagram_rays`):** `-4%` rate, `+0.14s` pause (Cognitive Load Theory)
- **Proof (`stat_slam`, `compare_cards`):** `+4%` rate, `-1 Hz` grounded certainty
- **Outro:** warm decisive close (`+0.12s` resolved tail)

## Using a Reference Audio Track or Music Bed

```json
{
  "vibe": "auto",
  "audio_ref": "audio/ref_video.mp4",
  "music_track": "audio/bg_music.mp3"
}
```
- **`audio_ref`:** Measures the reference track's arousal, brightness, and BPM to adapt Knit's narration rate/pitch and bed tone — *without* copying copyrighted audio.
- **`music_track`:** Loops/trims any `.mp3`/`.wav`/`.mp4` track, EQ-shapes it to the video's vibe, and **sidechain-ducks** it smoothly (−10.5 to −13 dB) whenever the narrator speaks.
- **Inspect any track standalone:** `python "<SKILL_DIR>/scripts/audio_vibe.py" "path/to/track.mp3"`

> **Honesty note:** Knit matches acoustic *vibe, pacing, brightness, and prosody* — it does **not** clone a specific person's biometric voiceprint (which requires separate consented voice-cloning models).
