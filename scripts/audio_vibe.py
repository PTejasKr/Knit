#!/usr/bin/env python3
"""Knit audio vibe profiler, behavioral prosody planner, and track remixer.

Uses deterministic DSP features grounded in affective audio research (RAVDESS /
MSP-Podcast Circumplex Model: valence, arousal, RMS energy, spectral centroid,
zero-crossing rate, tempo/BPM, pause ratio) — zero heavy ML model downloads.

Usage:
  python audio_vibe.py <audio_or_video_file>   # Print compact acoustic vibe JSON
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

import numpy as np

# ---------------------------------------------------------------------------
# Behavioral psychology vibe presets (rate/pitch deltas + bed synthesis specs)
# ---------------------------------------------------------------------------
VIBE_PROFILES: dict[str, dict[str, Any]] = {
    "curiosity": {
        "base_rate": 6,        # % speed (Veritasium conversational pull ~145 WPM)
        "base_pitch": 0,       # Hz shift
        "pause_s": 0.24,       # cognitive processing tail
        "bed_freqs": (110.0, 164.81, 220.0),  # warm A-open ambient
        "bed_bpm": 84.0,
        "bed_gain": 0.036,
        "duck_db": -12.0,
        "eq_filter": "lowpass=f=4200,equalizer=f=1800:t=q:w=1.2:g=-3",
    },
    "investigative": {
        "base_rate": 2,        # measured authority
        "base_pitch": -3,      # grounded lower F0 (trust/gravity cue)
        "pause_s": 0.20,       # crisp suspense tension
        "bed_freqs": (73.42, 110.0, 130.81),  # D-minor documentary drone
        "bed_bpm": 72.0,
        "bed_gain": 0.044,
        "duck_db": -11.0,
        "eq_filter": "lowpass=f=2400,bass=g=3:f=90,equalizer=f=2000:t=q:w=1.2:g=-4",
    },
    "hype": {
        "base_rate": 14,       # energetic launch reel
        "base_pitch": 2,       # bright arousal lift
        "pause_s": 0.12,       # tight zero-dead-air cuts
        "bed_freqs": (98.0, 146.83, 196.0),   # punchy G-power pulse
        "bed_bpm": 118.0,
        "bed_gain": 0.040,
        "duck_db": -10.5,
        "eq_filter": "highshelf=f=5000:g=2.5,equalizer=f=1900:t=q:w=1.1:g=-3",
    },
    "calm": {
        "base_rate": -4,       # unhurried comprehension (Cognitive Load Theory)
        "base_pitch": 0,
        "pause_s": 0.34,       # generous working-memory gap
        "bed_freqs": (130.81, 164.81, 196.0), # C-major soft pad
        "bed_bpm": 62.0,
        "bed_gain": 0.026,
        "duck_db": -13.0,
        "eq_filter": "lowpass=f=3000,equalizer=f=1800:t=q:w=1.2:g=-4",
    },
}


def decode_to_mono_wav(src: Path, out_wav: Path, sr: int = 24000, max_s: float = 90.0) -> bool:
    if not shutil.which("ffmpeg") or not src.exists():
        return False
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-t", str(max_s),
           "-vn", "-ac", "1", "-ar", str(sr), str(out_wav)]
    r = subprocess.run(cmd, capture_output=True)
    return r.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 1000


def analyze_audio_vibe(path: str | Path) -> dict[str, Any]:
    """Extract lightweight acoustic affect features (arousal, brightness, BPM, pause ratio)."""
    src = Path(path)
    sr = 24000
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "probe.wav"
        if not decode_to_mono_wav(src, wav, sr=sr, max_s=60.0):
            raise RuntimeError(f"Could not decode audio from: {src}")
        with wave.open(str(wav), "rb") as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0

    if len(pcm) < sr:
        raise RuntimeError("Audio too short for vibe analysis")

    hop = int(sr * 0.05)  # 50 ms frames
    n_hops = len(pcm) // hop
    frames = pcm[: n_hops * hop].reshape(n_hops, hop)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    db = 20.0 * np.log10(rms + 1e-9)
    mean_db = float(db.mean())
    p95_db = float(np.percentile(db, 95))
    pause_ratio = float(np.mean(db < -35.0))

    # Spectral centroid (brightness proxy via FFT magnitude mean)
    win = np.hanning(2048).astype(np.float32)
    step = 1024
    centroids = []
    freqs = np.fft.rfftfreq(2048, d=1.0 / sr)
    for start in range(0, min(len(pcm) - 2048, sr * 30), step):
        seg = pcm[start:start + 2048] * win
        mag = np.abs(np.fft.rfft(seg)) + 1e-12
        centroids.append(float(np.sum(freqs * mag) / np.sum(mag)))
    centroid_hz = float(np.median(centroids)) if centroids else 1500.0

    # Zero-crossing rate (percussive / high-arousal energy cue)
    zcr = float(np.mean(np.abs(np.diff(np.signbit(pcm).astype(np.int8)))))

    # Rough tempo/BPM via positive RMS onset autocorrelation (60..160 BPM)
    onset = np.maximum(0.0, np.diff(rms))
    onset -= onset.mean()
    if len(onset) < 4 or float(np.std(onset)) < 1e-7:
        bpm = 96.0
    else:
        ac = np.correlate(onset, onset, mode="full")[len(onset) - 1:]
        min_lag = int(60.0 / 160.0 / 0.05)
        max_lag = min(len(ac) - 1, int(60.0 / 60.0 / 0.05))
        if max_lag > min_lag:
            best_lag = min_lag + int(np.argmax(ac[min_lag:max_lag]))
            bpm = float(60.0 / (best_lag * 0.05))
        else:
            bpm = 96.0

    # Map features to Circumplex arousal [0..1] and brightness/valence proxy [0..1]
    arousal = float(np.clip((mean_db + 34.0) / 18.0 * 0.55 + (bpm - 65.0) / 85.0 * 0.25 + (1.0 - pause_ratio) * 0.20, 0.0, 1.0))
    brightness = float(np.clip((centroid_hz - 700.0) / 2600.0, 0.0, 1.0))

    if arousal >= 0.72 and brightness >= 0.42:
        vibe = "hype"
    elif arousal >= 0.52 and brightness < 0.42:
        vibe = "investigative"
    elif arousal < 0.42:
        vibe = "calm"
    else:
        vibe = "curiosity"

    return {
        "vibe": vibe,
        "arousal": round(arousal, 2),
        "brightness": round(brightness, 2),
        "mean_db": round(mean_db, 1),
        "p95_db": round(p95_db, 1),
        "centroid_hz": round(centroid_hz, 0),
        "zcr": round(zcr, 4),
        "tempo_bpm": round(bpm, 1),
        "pause_ratio": round(pause_ratio, 2),
        # Suggested voiceover rate/pitch tweaks derived from reference track
        "suggested_rate": int(round(np.clip((arousal - 0.5) * 26.0, -6, 16))),
        "suggested_pitch": int(round(np.clip((brightness - 0.45) * 8.0 - (1.0 - brightness) * 1.5, -4, 3))),
    }


def detect_storyboard_vibe(sb: dict) -> str:
    """Infer target vibe from storyboard accent, transitions, and scene mix."""
    accent = str(sb.get("accent", "green")).lower()
    scenes = sb.get("scenes", [])
    types = [s.get("type", "") for s in scenes]
    trs = [s.get("transition", "") for s in scenes]
    if accent == "red" or (types.count("halftone_dossier") >= 1 and "glitch_invert" in trs):
        return "investigative"
    if "diagram_rays" in types or "diagram_flow" in types:
        return "curiosity"
    if types.count("stat_slam") >= 1 or types.count("tile_slam") >= 1 or "whip_left" in trs:
        return "hype"
    return "curiosity"


def beat_prosody(vibe: str, scene: dict, idx: int, total: int,
                 base_rate: int | None = None, base_pitch: int | None = None) -> tuple[str, str, float]:
    """Return per-beat (edge_tts_rate, edge_tts_pitch, tail_pause_s) from behavioral prosody arc."""
    prof = VIBE_PROFILES.get(vibe, VIBE_PROFILES["curiosity"])
    rate = prof["base_rate"] if base_rate is None else base_rate
    pitch = prof["base_pitch"] if base_pitch is None else base_pitch
    pause = prof["pause_s"]
    stype = scene.get("type", "")

    if idx == 0:
        # Hook: slight energy + pitch lift to trigger orienting response
        rate += 3
        pitch += 2
        pause = max(0.14, pause - 0.04)
    elif stype in ("halftone_dossier", "scramble_text"):
        # Tension/authority: grounded deeper F0 + deliberate cadence
        rate -= 4
        pitch -= 2
        pause += 0.06
    elif stype in ("diagram_flow", "diagram_rays"):
        # Cognitive Load Theory: slightly slower clarity + processing gap after explanation
        rate -= 4
        pitch += 0
        pause += 0.14
    elif stype in ("stat_slam", "compare_cards"):
        # Punchy proof: brisk + grounded certainty
        rate += 4
        pitch -= 1
        pause = max(0.12, pause - 0.04)
    elif idx == total - 1:
        # Payoff/CTA: warm, decisive close
        rate += 1
        pitch -= 1
        pause += 0.12

    rate = int(max(-20, min(30, round(rate))))
    pitch = int(max(-8, min(8, round(pitch))))
    return f"{rate:+d}%", f"{pitch:+d}Hz", round(pause, 3)


def build_vibe_bed(n: int, sr: int, total_dur: float, vibe: str,
                   ref_profile: dict[str, Any] | None = None) -> np.ndarray:
    """Synthesize a musical vibe-matched bed (no external files needed)."""
    prof = VIBE_PROFILES.get(vibe, VIBE_PROFILES["curiosity"])
    t = np.arange(n, dtype=np.float32) / sr
    bpm = ref_profile["tempo_bpm"] if (ref_profile and 60 <= ref_profile.get("tempo_bpm", 0) <= 150) else prof["bed_bpm"]
    beat_hz = bpm / 60.0

    f1, f2, f3 = prof["bed_freqs"]
    # Subtle detuned warm harmonic bed
    pad = (0.50 * np.sin(2 * np.pi * f1 * t)
           + 0.30 * np.sin(2 * np.pi * f2 * t)
           + 0.20 * np.sin(2 * np.pi * f3 * t + 0.35))
    # Gentle breathing modulation locked to BPM
    mod = 0.62 + 0.38 * np.sin(2 * np.pi * (beat_hz * 0.25) * t)
    bed = pad * mod * prof["bed_gain"]

    if vibe == "hype":
        # Subtle muted rhythmic kick pulse on every beat
        beat_phase = (t * beat_hz) % 1.0
        kick_env = np.exp(-beat_phase * 14.0)
        kick = np.sin(2 * np.pi * (52.0 + 48.0 * np.exp(-beat_phase * 22.0)) * beat_phase / beat_hz) * kick_env
        bed += kick.astype(np.float32) * 0.045
    elif vibe == "investigative":
        # Slow moody double-pulse bass throb
        beat_phase = (t * beat_hz * 0.5) % 1.0
        throb = np.exp(-beat_phase * 5.0) * np.sin(2 * np.pi * 55.0 * t)
        bed += throb.astype(np.float32) * 0.032

    env = np.minimum(1.0, t / 0.5) * np.minimum(1.0, np.maximum(0.0, (total_dur - t) / 0.9))
    return (bed * env).astype(np.float32)


def load_remixed_track(track_path: Path, n: int, sr: int, total_dur: float, vibe: str) -> np.ndarray | None:
    """Loop, trim, and vibe-EQ a user-supplied audio/music track using ffmpeg."""
    if not shutil.which("ffmpeg") or not track_path.exists():
        return None
    prof = VIBE_PROFILES.get(vibe, VIBE_PROFILES["curiosity"])
    eq = prof["eq_filter"]
    with tempfile.TemporaryDirectory() as td:
        out_wav = Path(td) / "remix.wav"
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(track_path),
            "-t", f"{total_dur + 0.6:.2f}",
            "-af", f"{eq},afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.2, total_dur - 1.0):.2f}:d=1.0",
            "-vn", "-ac", "1", "-ar", str(sr), str(out_wav),
        ]
        if subprocess.run(cmd, capture_output=True).returncode != 0 or not out_wav.exists():
            return None
        with wave.open(str(out_wav), "rb") as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    if len(pcm) == 0:
        return None
    # Normalize gentle bed level before sidechain ducking
    rms = float(np.sqrt(np.mean(pcm * pcm) + 1e-12))
    pcm = pcm * (0.14 / max(rms, 1e-4))
    out = np.zeros(n, dtype=np.float32)
    m = min(n, len(pcm))
    out[:m] = np.clip(pcm[:m], -0.8, 0.8)
    return out


def apply_sidechain_duck(bed: np.ndarray, voice: np.ndarray, sr: int, duck_db: float = -12.0) -> np.ndarray:
    """Smoothly duck music bed whenever narration speaks (like pro documentary editors)."""
    hop = int(sr * 0.025)
    n_hops = len(voice) // hop
    if n_hops < 2:
        return bed
    v_rms = np.sqrt(np.mean(voice[: n_hops * hop].reshape(n_hops, hop) ** 2, axis=1) + 1e-12)
    speaking = (20.0 * np.log10(v_rms + 1e-9) > -34.0).astype(np.float32)
    # Smooth attack/release envelope (~150 ms)
    k = 8
    smooth = np.convolve(speaking, np.ones(k, dtype=np.float32) / k, mode="same")
    duck_lin = 10.0 ** (duck_db / 20.0)
    gain_hop = 1.0 - smooth * (1.0 - duck_lin)
    gain = np.interp(np.arange(len(bed)), np.arange(n_hops) * hop + hop * 0.5, gain_hop).astype(np.float32)
    return bed * gain


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python audio_vibe.py <audio_or_video_file>", file=sys.stderr)
        return 1
    info = analyze_audio_vibe(sys.argv[1])
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
