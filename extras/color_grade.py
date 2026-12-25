#!/usr/bin/env python3
"""Knit zero-token filmic color-science & grading engine (Rec.709 / ACES-inspired).

Applies consistent cinematic grading across animated image renders, live UI clips,
and editorial backdrops so every element blends into one unified frame:
  1. Exposure EV gain + filmic toe-lift / highlight shoulder roll-off (LUT-cached)
  2. Kelvin temperature & green/magenta tint balance
  3. Luminance-weighted shadow/highlight split-toning
  4. Skin/highlight-safe vibrance & global saturation control

Usage:
  python color_grade.py --list
  python color_grade.py --grade in.png out.png --profile editorial_noir
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

MODULES_DIR = Path(__file__).resolve().parent.parent / "modules"
COLOR_JSON = MODULES_DIR / "color_science.json"


def load_color_catalog() -> dict[str, Any]:
    if COLOR_JSON.exists():
        try:
            return json.loads(COLOR_JSON.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return {"profiles": {"neutral": {"exposure_ev": 0.0, "contrast": 1.0}}, "preset_defaults": {}, "backdrop_defaults": {}}


def resolve_grade_profile(profile: str | None = None, preset_name: str | None = None) -> tuple[str, dict[str, Any]]:
    cat = load_color_catalog()
    profs = cat.get("profiles") or {}
    key = str(profile or "auto").lower().strip()
    if key in ("none", "off", "raw", "neutral"):
        return "neutral", profs.get("neutral", {})
    if key == "auto":
        mapped = (cat.get("preset_defaults") or {}).get((preset_name or "").lower())
        if mapped and mapped in profs:
            return mapped, profs[mapped]
        return "warm_documentary", profs.get("warm_documentary", next(iter(profs.values()), {}))
    if key in profs:
        return key, profs[key]
    return "warm_documentary", profs.get("warm_documentary", {})


class ColorGrader:
    """Fast precomputed RGB LUT + split-tone grader (< 1.5 ms/frame at 1080p)."""

    def __init__(self, profile_name: str = "warm_documentary", cfg: dict[str, Any] | None = None):
        if cfg is None:
            profile_name, cfg = resolve_grade_profile(profile_name)
        self.name = profile_name
        self.cfg = cfg or {}
        self.enabled = profile_name != "neutral"
        self.sat = float(self.cfg.get("saturation", 1.0))
        self.vib = float(self.cfg.get("vibrance", 0.0))
        self._lut = self._build_channel_luts() if self.enabled else None

    def _build_channel_luts(self) -> np.ndarray:
        """Build 256x1x3 uint8 LUT combining exposure, S-curve contrast, toe/shoulder, WB & split-tone."""
        x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
        ev_gain = float(2.0 ** float(self.cfg.get("exposure_ev", 0.0)))
        contrast = float(self.cfg.get("contrast", 1.0))
        toe = float(self.cfg.get("toe_lift", 0.0))
        shoulder = float(self.cfg.get("shoulder_rolloff", 0.0))
        temp = float(self.cfg.get("temp_shift", 0.0))
        tint = float(self.cfg.get("tint_shift", 0.0))
        sh_rgb = self.cfg.get("shadow_rgb") or [0.0, 0.0, 0.0]
        hi_rgb = self.cfg.get("highlight_rgb") or [0.0, 0.0, 0.0]

        # 1. Exposure + gentle linear pivot S-curve contrast
        y = np.clip(x * ev_gain, 0.0, 1.25)
        y = (y - 0.5) * contrast + 0.5
        # 2. Filmic toe lift (never crushes darks) & soft highlight shoulder roll-off
        y = np.clip(y, 0.0, 1.35)
        y = toe + (1.0 - toe) * y
        if shoulder > 0.0:
            # Smooth asymptotic shoulder compression above 0.65 luminance
            over = np.maximum(0.0, y - 0.65)
            y = np.where(y > 0.65, 0.65 + over / (1.0 + over * shoulder * 2.4), y)
        y = np.clip(y, 0.0, 1.0)

        # Smooth shadow / highlight weights for split-toning
        w_sh = (1.0 - y) ** 1.65
        w_hi = y ** 1.65
        wb = [temp, tint * 0.6, -temp]

        lut = np.zeros((256, 1, 3), dtype=np.uint8)
        for ch in range(3):
            c_curve = y + wb[ch] * (0.28 + 0.52 * y) + float(sh_rgb[ch]) * w_sh + float(hi_rgb[ch]) * w_hi
            lut[:, 0, ch] = np.clip(c_curve * 255.0, 0.0, 255.0).astype(np.uint8)
        return lut

    def apply(self, frame_rgb: np.ndarray, strength: float = 1.0) -> np.ndarray:
        """Apply LUT + protected vibrance/saturation to an RGB uint8 frame (H, W, 3)."""
        if not self.enabled or strength <= 0.001 or self._lut is None:
            return frame_rgb
        graded = cv2.LUT(frame_rgb, self._lut)
        if abs(self.sat - 1.0) > 0.01 or abs(self.vib) > 0.01:
            hsv = cv2.cvtColor(graded, cv2.COLOR_RGB2HSV).astype(np.float32)
            s = hsv[:, :, 1] / 255.0
            # Vibrance boosts low-saturation colors while protecting already-saturated highlights/skin
            s = s * self.sat + self.vib * (1.0 - s) * s
            hsv[:, :, 1] = np.clip(s * 255.0, 0.0, 255.0)
            graded = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
        if strength >= 0.999:
            return graded
        return cv2.addWeighted(graded, float(strength), frame_rgb, 1.0 - float(strength), 0.0)


def grade_image_file(in_path: Path | str, out_path: Path | str, profile: str = "warm_documentary", strength: float = 1.0) -> Path:
    arr = np.asarray(Image.open(in_path).convert("RGB"), dtype=np.uint8)
    out = ColorGrader(profile).apply(arr, strength=strength)
    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out).save(dst)
    return dst


def main() -> int:
    ap = argparse.ArgumentParser(description="Knit zero-token filmic color grader.")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--grade", nargs=2, metavar=("IN", "OUT"))
    ap.add_argument("--profile", default="editorial_noir")
    ap.add_argument("--strength", type=float, default=1.0)
    args = ap.parse_args()
    if args.list:
        cat = load_color_catalog()
        print("=== Knit Color-Science Profiles ===")
        for k, v in (cat.get("profiles") or {}).items():
            print(f"  {k:<18} EV={v.get('exposure_ev', 0):+.2f}  C={v.get('contrast', 1):.2f}  sat={v.get('saturation', 1):.2f}  {v.get('label')}")
        return 0
    if args.grade:
        dst = grade_image_file(args.grade[0], args.grade[1], profile=args.profile, strength=args.strength)
        print(f"GRADED ({args.profile}, strength={args.strength:.2f}) -> {dst}")
        return 0
    ap.error("Provide --list or --grade IN OUT.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
