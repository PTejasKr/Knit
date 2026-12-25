#!/usr/bin/env python3
"""Knit — deterministic kinetic documentary & demo video renderer (30fps MP4).

Blends dark editorial kinetic motion graphics (halftone cutouts, stacked echoes,
torn-paper clippings, bounding-box lock-ons, split-band invert wipes, glitch hits,
highlighter zooms, giant numeral slams, card escalations, scramble text) with
Veritasium-style progressive visual storytelling (drafting-grid flowcharts,
signal/ray diagrams, curiosity-driven narration synced with word-level captions,
bundled SIL-OFL poster font pairings, and subtle SFX).

Usage:
  python render_video.py <storyboard.json> <output.mp4> [--preview] [--no-tts] [--no-sfx]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
import importlib.util
import wave
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_vibe as av

EXTRAS_DIR = Path(__file__).resolve().parent.parent / "extras"


def _extra_exists(name: str) -> bool:
    return (EXTRAS_DIR / f"{name}.py").is_file()


def _load_extra(name: str):
    """Lazy-load an optional module from extras/ (never imported in the lean core path)."""
    if name in sys.modules:
        return sys.modules[name]
    if EXTRAS_DIR.is_dir() and str(EXTRAS_DIR) not in sys.path:
        sys.path.insert(0, str(EXTRAS_DIR))
    try:
        return importlib.import_module(name)
    except ImportError as exc:
        raise RuntimeError(
            f"Optional module 'extras/{name}.py' is not installed. "
            "Re-run install.ps1 -WithExtras (or ./install.sh --with-extras), "
            f"or run 'python extras/{name}.py' manually from the repo."
        ) from exc

# ---------------------------------------------------------------------------
# Color system & bundled SIL-OFL poster font pairings
# ---------------------------------------------------------------------------
PALETTE = {
    "dark": (8, 9, 12),
    "paper": (236, 233, 226),      # warm tactile newsprint (matches V1 16.5s & V2 9.0s)
    "paper_hi": (246, 243, 237),   # bright torn-fiber edge rim
    "blueprint": (10, 15, 23),
    "ink": (18, 20, 24),
    "white": (246, 246, 244),
    "muted": (152, 158, 168),
    "green": (118, 185, 0),
    "red": (204, 34, 42),
    "amber": (245, 166, 35),
    "yellow": (255, 224, 48),
    "cyan": (41, 182, 246),
}

FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"

# Variable-font axis presets (SIL OFL Google Fonts bundled in <SKILL_DIR>/fonts/)
# Each entry: (filename, optional_axes_list)
FONT_PAIRINGS: dict[str, dict[str, list[tuple[str, list[float] | None]]]] = {
    "swiss": {
        "impact":  [("Anton-Regular.ttf", None)],
        "display": [("SpaceGrotesk-Bold.ttf", [700]), ("Anton-Regular.ttf", None)],
        "body":    [("Inter-Bold.ttf", [28, 700])],
        "regular": [("Inter-Bold.ttf", [18, 450])],
        "serif":   [("PlayfairDisplay-Bold.ttf", [800])],
        "gothic":  [("UnifrakturMaguntia-Book.ttf", None)],
        "mono":    [("JetBrainsMono-Bold.ttf", [700]), ("SpaceMono-Bold.ttf", None)],
    },
    "editorial": {
        "impact":  [("BebasNeue-Regular.ttf", None), ("Anton-Regular.ttf", None)],
        "display": [("PlayfairDisplay-Bold.ttf", [800])],
        "body":    [("Inter-Bold.ttf", [28, 700])],
        "regular": [("Inter-Bold.ttf", [18, 450])],
        "serif":   [("PlayfairDisplay-Bold.ttf", [700])],
        "gothic":  [("UnifrakturMaguntia-Book.ttf", None)],
        "mono":    [("SpaceMono-Bold.ttf", None)],
    },
    "brutalist": {
        "impact":  [("Anton-Regular.ttf", None)],
        "display": [("Syne-ExtraBold.ttf", [800])],
        "body":    [("Inter-Bold.ttf", [28, 700])],
        "regular": [("Inter-Bold.ttf", [18, 450])],
        "serif":   [("PlayfairDisplay-Bold.ttf", [800])],
        "gothic":  [("UnifrakturMaguntia-Book.ttf", None)],
        "mono":    [("SpaceMono-Bold.ttf", None)],
    },
}

ACTIVE_FONT_PAIR = "swiss"
ACTIVE_FONT_SPEC: dict[str, Any] = {}

FONT_CANDIDATES = {
    "impact": [
        r"C:\Windows\Fonts\impact.ttf",
        r"C:\Windows\Fonts\ARIALNB.TTF",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
    ],
    "display": [
        r"C:\Windows\Fonts\bahnschrift.ttf",
        r"C:\Windows\Fonts\GOTHICB.TTF",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ],
    "body": [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ],
    "regular": [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ],
    "serif": [
        r"C:\Windows\Fonts\georgiab.ttf",
        r"C:\Windows\Fonts\cambriab.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    ],
    "gothic": [
        r"C:\Windows\Fonts\gothicg_.ttf",
        r"C:\Windows\Fonts\gothice_.ttf",
        r"C:\Windows\Fonts\georgiab.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    ],
    "mono": [
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/System/Library/Fonts/Menlo.ttc",
    ],
}


@lru_cache(maxsize=256)
def get_font(kind: str, size: int, pair: str | None = None) -> ImageFont.FreeTypeFont:
    size = max(10, int(size))
    p = (pair or ACTIVE_FONT_PAIR).lower()
    entries = []
    if pair is None and ACTIVE_FONT_SPEC:
        entries = list((ACTIVE_FONT_SPEC.get("roles") or {}).get(kind, []))
    if not entries:
        entries = FONT_PAIRINGS.get(p, FONT_PAIRINGS["swiss"]).get(kind, [])
    for fname, axes in entries:
        fpath = Path(fname)
        if not fpath.is_absolute():
            fpath = FONTS_DIR / fname
        if fpath.exists():
            try:
                fnt = ImageFont.truetype(str(fpath), size)
                if axes:
                    try:
                        fnt.set_variation_by_axes(axes)
                    except Exception:
                        pass
                return fnt
            except Exception:
                continue
    for path in FONT_CANDIDATES.get(kind, FONT_CANDIDATES["display"]):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097F" for ch in text)


def _has_raqm() -> bool:
    try:
        from PIL import features
        return bool(features.check("raqm"))
    except Exception:
        return False


def has_unsupported_script(text: str) -> str | None:
    """Flag scripts & symbols (incl. emoji/checkmarks) without a bundled fallback font (prevents '?' tofu boxes)."""
    for ch in text:
        cp = ord(ch)
        if 0x0600 <= cp <= 0x06FF:
            return "Arabic"
        if 0x4E00 <= cp <= 0x9FFF:
            return "CJK"
        if 0x3040 <= cp <= 0x30FF:
            return "Japanese"
        if 0xAC00 <= cp <= 0xD7AF:
            return "Korean"
        if 0x0E00 <= cp <= 0x0E7F:
            return "Thai"
        if (0x1F000 <= cp <= 0x1FAFF) or (0x2600 <= cp <= 0x27BF) or (0x2300 <= cp <= 0x23FF) or cp in (0xFE0F, 0x200D):
            return "Emoji/Symbol"
    return None


def _strip_emoji(text: str) -> str:
    """Strip emoji/pictographs/variation selectors from burned-in video text (SRT keeps originals!)."""
    out = []
    for ch in str(text):
        cp = ord(ch)
        if (0x1F000 <= cp <= 0x1FAFF) or (0x2600 <= cp <= 0x27BF) or (0x2300 <= cp <= 0x23FF) or cp in (0xFE0F, 0x200D):
            continue
        out.append(ch)
    return " ".join("".join(out).split())


@lru_cache(maxsize=64)
def get_devanagari_font(size: int) -> ImageFont.FreeTypeFont:
    fpath = FONTS_DIR / "NotoSansDevanagari-Bold.ttf"
    if fpath.exists():
        fnt = ImageFont.truetype(str(fpath), max(10, int(size)))
        try:
            fnt.set_variation_by_axes([700, 100])
        except Exception:
            pass
        return fnt
    return get_font("body", size)


def pick_font_for_text(font: ImageFont.FreeTypeFont, text: str) -> ImageFont.FreeTypeFont:
    """Switch cleanly to Noto Sans Devanagari whenever Hindi/Devanagari characters appear."""
    if text and has_devanagari(text):
        sz = getattr(font, "size", 36)
        return get_devanagari_font(int(sz))
    return font


def resolve_accent(name: str | None) -> tuple[int, int, int]:
    if not name:
        return PALETTE["green"]
    if name.startswith("#") and len(name) == 7:
        return (int(name[1:3], 16), int(name[3:5], 16), int(name[5:7], 16))
    return PALETTE.get(name.lower(), PALETTE["green"])


# ---------------------------------------------------------------------------
# Easing helpers
# ---------------------------------------------------------------------------
def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def ease_out_cubic(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def ease_out_back(t: float, s: float = 1.5) -> float:
    t = clamp(t)
    return 1.0 + (s + 1.0) * (t - 1.0) ** 3 + s * (t - 1.0) ** 2


def ease_out_expo(t: float) -> float:
    t = clamp(t)
    return 1.0 if t >= 1.0 else 1.0 - 2.0 ** (-10.0 * t)


def ease_spring(t: float, damping: float = 0.72, freq: float = 11.0) -> float:
    """Critically/slightly underdamped spring curve (expensive organic settle, no harsh stop)."""
    t = clamp(t)
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return 1.0 - math.exp(-damping * freq * t) * math.cos(freq * math.sqrt(max(0.05, 1.0 - damping * damping)) * t)


def draw_masked_lines(base_img: Image.Image, lines: list[str], x: int, y_start: int,
                      line_h: int, font: ImageFont.FreeTypeFont, fill: tuple[int, int, int],
                      t: float, start: float = 0.0, stagger: float = 0.075,
                      dur: float = 0.42, max_lines: int = 4, align_center: bool = False,
                      cx: int | None = None) -> None:
    """Masked baseline rise text transfer (overflow:hidden per line + staggered cubic/spring ease)."""
    d_measure = ImageDraw.Draw(base_img)
    for i, ln in enumerate(lines[:max_lines]):
        lp = ease_out_expo((t - (start + i * stagger)) / max(0.08, dur))
        if lp <= 0.01:
            continue
        f_line = pick_font_for_text(font, ln)
        ly = y_start + i * line_h
        strip_h = int(line_h * 1.25)
        strip = Image.new("RGBA", (base_img.width, strip_h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(strip)
        dy = int((1.0 - lp) * strip_h * 0.85)
        alpha = int(255 * clamp(lp * 1.35))
        col_a = (*fill, alpha)
        if align_center and cx is not None:
            tw = d_measure.textlength(ln, font=f_line)
            sd.text((cx - tw / 2, dy), ln, font=f_line, fill=col_a)
        else:
            sd.text((x, dy), ln, font=f_line, fill=col_a)
        base_img.alpha_composite(strip, (0, ly))


def build_caption_pages(words: list[dict], max_words: int = 6,
                        max_dur_s: float = 1.65, max_chars: int = 38) -> list[tuple[int, int]]:
    """Group word timestamps into readable, balanced pages (prevents orphan words & wide lines)."""
    if not words:
        return []
    pages: list[tuple[int, int]] = []
    start = 0
    while start < len(words):
        end = start + 1
        while end < len(words) and (end - start) < max_words:
            span = words[end]["end"] - words[start]["start"]
            chars = sum(len(w["word"]) + 1 for w in words[start:end + 1])
            if span > max_dur_s or chars > max_chars:
                break
            end += 1
        pages.append((start, end))
        start = end
    # Merge lonely 1-word trailing orphan onto previous page if it stays compact
    if len(pages) >= 2 and (pages[-1][1] - pages[-1][0]) == 1:
        ps, pe = pages[-2]
        if (pe - ps) <= max_words:
            pages[-2] = (ps, pages[-1][1])
            pages.pop()
    return pages


# ---------------------------------------------------------------------------
# Image & styling helpers
# ---------------------------------------------------------------------------
def placeholder_image(label: str, w: int, h: int, accent: tuple[int, int, int]) -> Image.Image:
    """Clean labeled wireframe slot card when a user asset hasn't been dropped in yet."""
    img = Image.new("RGBA", (w, h), (18, 22, 30, 255))
    d = ImageDraw.Draw(img)
    step = max(24, min(w, h) // 10)
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=(36, 44, 58, 255), width=1)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=(36, 44, 58, 255), width=1)
    d.rectangle([10, 10, w - 10, h - 10], outline=(*accent, 210), width=3)
    d.line([(16, 16), (w - 16, h - 16)], fill=(60, 72, 92, 140), width=2)
    d.line([(w - 16, 16), (16, h - 16)], fill=(60, 72, 92, 140), width=2)
    f1 = get_font("mono", max(14, min(w, h) // 16))
    f2 = get_font("regular", max(12, min(w, h) // 22))
    txt = (label or "DROP IMAGE").upper()[:26]
    tw = d.textlength(txt, font=f1)
    d.rectangle([w // 2 - tw // 2 - 14, h // 2 - 28, w // 2 + tw // 2 + 14, h // 2 + 28],
                fill=(10, 12, 16, 225), outline=(*accent, 220), width=2)
    d.text((w // 2 - tw // 2, h // 2 - 18), txt, fill=PALETTE["white"], font=f1)
    sub = "place in assets/"
    sw = d.textlength(sub, font=f2)
    d.text((w // 2 - sw // 2, h // 2 + 40), sub, fill=PALETTE["muted"], font=f2)
    return img


VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}


class AssetCache:
    def __init__(self, assets_dir: Path):
        self.assets_dir = assets_dir
        self._raw: dict[str, Image.Image | None] = {}
        self._fit: dict[tuple, Image.Image] = {}
        # Sequential read cache: (cap, fps, dur, last_idx, last_pil)
        self._caps: dict[str, list[Any]] = {}

    def _resolve(self, name: str | None) -> Path | None:
        if not name:
            return None
        p = Path(name)
        if not p.is_absolute():
            p = self.assets_dir / name
        return p if (p.exists() and p.is_file()) else None

    def is_video(self, name: str | None) -> bool:
        p = self._resolve(name)
        return bool(p and p.suffix.lower() in VIDEO_EXTS)

    def _video_frame(self, name: str, t: float, clip_start: float = 0.0,
                     clip_end: float | None = None) -> Image.Image | None:
        """Sequential frame reader with optional clip_start/clip_end trim (avoids random seek stutter!)."""
        p = self._resolve(name)
        if p is None:
            return None
        key = str(p)
        if key not in self._caps:
            cap = cv2.VideoCapture(key)
            fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
            n_fr = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            dur = (n_fr / fps) if (fps > 0 and n_fr > 0) else 0.0
            self._caps[key] = [cap, fps, dur, -1, None]
        state = self._caps[key]
        cap, fps, dur, last_idx, last_pil = state
        if dur <= 0.05:
            return None
        c0 = max(0.0, min(dur - 0.05, float(clip_start or 0.0)))
        c1 = min(dur, float(clip_end)) if (clip_end and clip_end > c0 + 0.05) else dur
        span = max(0.05, c1 - c0)
        abs_t = c0 + (max(0.0, t) % span)
        target_idx = int(round(abs_t * fps))
        if target_idx == last_idx and last_pil is not None:
            return last_pil
        # Read sequentially when stepping forward within 1–6 frames (zero keyframe seek penalty!)
        if 0 <= last_idx < target_idx <= last_idx + 6:
            fr = None
            ok = False
            while last_idx < target_idx:
                ok, fr = cap.read()
                last_idx += 1
                if not ok:
                    break
        else:
            cap.set(cv2.CAP_PROP_POS_FRAMES, target_idx)
            ok, fr = cap.read()
            last_idx = target_idx
        if not ok or fr is None:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(c0 * fps)))
            ok, fr = cap.read()
            last_idx = int(round(c0 * fps))
        if not ok or fr is None:
            return last_pil
        pil = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)).convert("RGBA")
        state[3] = last_idx
        state[4] = pil
        return pil

    def get(self, name: str | None) -> Image.Image | None:
        if not name:
            return None
        if self.is_video(name):
            return self._video_frame(name, 0.0)
        if name in self._raw:
            return self._raw[name]
        p = self._resolve(name)
        if p is not None:
            try:
                im = Image.open(p).convert("RGBA")
                self._raw[name] = im
                return im
            except Exception:
                pass
        self._raw[name] = None
        return None

    def fit(self, name: str | None, tw: int, th: int, mode: str = "cover",
            accent: tuple[int, int, int] = PALETTE["green"]) -> Image.Image:
        key = (name, tw, th, mode, accent)
        if key in self._fit:
            return self._fit[key]
        im = self.get(name)
        if im is None:
            out = placeholder_image(name or "ASSET SLOT", tw, th, accent)
        elif mode == "contain":
            out = im.copy()
            out.thumbnail((tw, th), Image.Resampling.LANCZOS)
        else:
            out = ImageOps.fit(im, (tw, th), method=Image.Resampling.LANCZOS)
        self._fit[key] = out
        return out

    def fit_at(self, name: str | None, tw: int, th: int, t: float, mode: str = "cover",
               accent: tuple[int, int, int] = PALETTE["green"],
               clip_start: float = 0.0, clip_end: float | None = None) -> Image.Image:
        """Like fit(), but advances live .mp4/.webm/.mov clips sequentially with optional trim."""
        if name and self.is_video(name):
            fr = self._video_frame(name, t, clip_start=clip_start, clip_end=clip_end)
            if fr is not None:
                if mode == "contain":
                    fr.thumbnail((tw, th), Image.Resampling.BILINEAR)
                    return fr
                return ImageOps.fit(fr, (tw, th), method=Image.Resampling.BILINEAR)
        return self.fit(name, tw, th, mode, accent)

    def close(self):
        for state in self._caps.values():
            try:
                state[0].release()
            except Exception:
                pass
        self._caps.clear()

    def list_available(self) -> list[str]:
        if not self.assets_dir.exists():
            return []
        out = []
        for f in sorted(self.assets_dir.iterdir()):
            if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
                out.append(f.name)
        return out


def make_stroke_echo(rgba: Image.Image, stroke_px: int = 8,
                     stroke_color: tuple[int, int, int] = (246, 246, 244)) -> Image.Image:
    """Create a solid silhouette stroke behind an image (cutout card or alpha subject)."""
    w, h = rgba.size
    pad = stroke_px * 2
    out = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    alpha = rgba.split()[-1]
    dilated = alpha.filter(ImageFilter.MaxFilter(stroke_px * 2 + 1))
    bg = Image.new("RGBA", (w + pad * 2, h + pad * 2), (*stroke_color, 255))
    mask = Image.new("L", (w + pad * 2, h + pad * 2), 0)
    mask.paste(dilated, (pad, pad))
    out.paste(bg, (0, 0), mask)
    out.paste(rgba, (pad, pad), rgba)
    return out


def halftone_bw(img: Image.Image, dot: int = 6) -> Image.Image:
    """Crisp editorial halftone dot-matrix monochrome treatment (V1 0:10 aesthetic)."""
    gray = np.array(img.convert("L"), dtype=np.float32)
    h, w = gray.shape
    # Slight S-curve contrast push
    gray = np.clip((gray - 115.0) * 1.45 + 128.0, 0, 255)
    out = np.full((h, w), 10, dtype=np.uint8)
    for y in range(0, h, dot):
        for x in range(0, w, dot):
            cell = gray[y:min(y + dot, h), x:min(x + dot, w)]
            lum = float(cell.mean()) / 255.0
            r = int((lum ** 0.85) * (dot * 0.58))
            if r > 0:
                cv2.circle(out, (x + dot // 2, y + dot // 2), r, 246, -1, lineType=cv2.LINE_AA)
    return Image.fromarray(out, mode="L").convert("RGB")


def make_paper_texture(w: int, h: int, base_rgb: tuple[int, int, int] = PALETTE["paper"],
                       seed: int = 7) -> Image.Image:
    """Procedural warm archival paper texture with subtle organic fibers & edge vignette."""
    rng = np.random.default_rng(seed)
    base = np.full((h, w, 3), base_rgb, dtype=np.float32)
    # Soft low-frequency warm/cool clouding (paper aging)
    low = rng.normal(0, 7.0, (max(4, h // 48), max(4, w // 48))).astype(np.float32)
    low_up = cv2.resize(low, (w, h), interpolation=cv2.INTER_CUBIC)
    # Fine tooth grain
    fine = rng.normal(0, 3.6, (h // 2, w // 2)).astype(np.float32)
    fine_up = cv2.resize(fine, (w, h), interpolation=cv2.INTER_LINEAR)
    # Subtle warm horizontal paper fibers
    fib = rng.normal(0, 2.2, (h // 2, max(4, w // 14))).astype(np.float32)
    fib_up = cv2.resize(fib, (w, h), interpolation=cv2.INTER_LINEAR)
    delta = (low_up + fine_up + fib_up)[:, :, None]
    # Gentle studio corner vignette (matches V2 28.5s tactile frame)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx - w * 0.5) / (w * 0.56)) ** 2 + ((yy - h * 0.5) / (h * 0.62)) ** 2
    vig = 1.0 - np.clip((r2 - 0.18) * 0.16, 0.0, 0.18)
    out = (base + delta) * vig[:, :, None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")


def _jagged_edge(length: int, amp: float, seed: int) -> np.ndarray:
    """Multi-frequency organic torn-paper displacement profile."""
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, length, dtype=np.float32)
    prof = (
        0.55 * np.sin(2 * np.pi * x * rng.uniform(5.0, 8.0) + rng.uniform(0, 6.28))
        + 0.30 * np.sin(2 * np.pi * x * rng.uniform(17.0, 27.0) + rng.uniform(0, 6.28))
        + 0.20 * rng.uniform(-1.0, 1.0, length).astype(np.float32)
    )
    prof = np.convolve(prof, np.ones(5, dtype=np.float32) / 5.0, mode="same")
    return prof * amp


def torn_paper_card(img: Image.Image, tear_px: int = 10, seed: int = 11,
                    rim_px: int = 6, shadow: bool = True) -> Image.Image:
    """Wrap any RGB/RGBA image in a realistic torn-paper deckle edge with fiber rim & shadow."""
    src = img.convert("RGBA")
    w, h = src.size
    pad = tear_px * 2 + rim_px + (16 if shadow else 4)
    cw, ch = w + pad * 2, h + pad * 2

    top_e = _jagged_edge(w, tear_px * 0.65, seed)
    bot_e = _jagged_edge(w, tear_px * 0.65, seed + 1)
    lft_e = _jagged_edge(h, tear_px * 0.55, seed + 2)
    rgt_e = _jagged_edge(h, tear_px * 0.55, seed + 3)

    # Outer polygon points (slightly expanded by rim_px for white torn paper fibers)
    def build_poly(expand: float) -> list[tuple[float, float]]:
        pts = []
        step = max(4, w // 90)
        for x in range(0, w, step):
            pts.append((pad + x, pad - expand + top_e[x]))
        pts.append((pad + w + expand, pad - expand + top_e[-1]))
        step_y = max(4, h // 60)
        for y in range(0, h, step_y):
            pts.append((pad + w + expand + rgt_e[y], pad + y))
        pts.append((pad + w + expand, pad + h + expand + bot_e[-1]))
        for x in range(w - 1, -1, -step):
            pts.append((pad + x, pad + h + expand + bot_e[x]))
        pts.append((pad - expand, pad + h + expand + bot_e[0]))
        for y in range(h - 1, -1, -step_y):
            pts.append((pad - expand + lft_e[y], pad + y))
        return pts

    outer_m = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(outer_m).polygon(build_poly(rim_px), fill=255)
    inner_m = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(inner_m).polygon(build_poly(-1.0), fill=255)

    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", (cw, ch), (6, 8, 12, 130))
        sh_m = outer_m.filter(ImageFilter.GaussianBlur(10))
        out.paste(sh, (8, 12), sh_m)

    # Subtle textured off-white fibrous rim
    paper_rim = Image.new("RGBA", (cw, ch), (*PALETTE["paper_hi"], 255))
    out.paste(paper_rim, (0, 0), outer_m)
    src_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    src_layer.paste(src, (pad, pad))
    out.paste(src_layer, (0, 0), inner_m)
    return out


SHAPES = ("circle", "hex", "octagon", "wafer", "arch", "pill", "diamond", "torn", "rect")


def _shape_polygon(w: int, h: int, shape: str, pad: int = 0, expand: float = 0.0,
                   seed: int = 11) -> list[tuple[float, float]] | None:
    """Return polygon vertices for angular/scalloped/torn shapes; None for ellipse/arch/pill/rect."""
    cx, cy = pad + w / 2.0, pad + h / 2.0
    rx, ry = w / 2.0 + expand, h / 2.0 + expand
    if shape == "hex":
        return [(cx + rx * math.cos(math.radians(60 * k - 30)),
                 cy + ry * math.sin(math.radians(60 * k - 30))) for k in range(6)]
    if shape == "octagon":
        ch = min(rx, ry) * 0.36
        return [
            (cx - rx + ch, cy - ry), (cx + rx - ch, cy - ry),
            (cx + rx, cy - ry + ch), (cx + rx, cy + ry - ch),
            (cx + rx - ch, cy + ry), (cx - rx + ch, cy + ry),
            (cx - rx, cy + ry - ch), (cx - rx, cy - ry + ch),
        ]
    if shape == "diamond":
        return [(cx, cy - ry), (cx + rx, cy), (cx, cy + ry), (cx - rx, cy)]
    if shape == "wafer":
        # Scalloped postage-stamp / wafer edge (classic editorial portrait & sticker cutout!)
        n_x = max(8, int(w // 38))
        n_y = max(6, int(h // 38))
        pts: list[tuple[float, float]] = []
        amp = max(4.0, min(w, h) * 0.022)
        for i in range(n_x * 4 + 1):
            u = i / (n_x * 4)
            pts.append((pad - expand + (w + 2 * expand) * u,
                        pad - expand + abs(math.sin(u * n_x * math.pi)) * amp - amp * 0.3))
        for i in range(1, n_y * 4 + 1):
            u = i / (n_y * 4)
            pts.append((pad + w + expand - abs(math.sin(u * n_y * math.pi)) * amp + amp * 0.3,
                        pad - expand + (h + 2 * expand) * u))
        for i in range(1, n_x * 4 + 1):
            u = 1.0 - i / (n_x * 4)
            pts.append((pad - expand + (w + 2 * expand) * u,
                        pad + h + expand - abs(math.sin(u * n_x * math.pi)) * amp + amp * 0.3))
        for i in range(1, n_y * 4):
            u = 1.0 - i / (n_y * 4)
            pts.append((pad - expand + abs(math.sin(u * n_y * math.pi)) * amp - amp * 0.3,
                        pad - expand + (h + 2 * expand) * u))
        return pts
    if shape == "torn":
        top_e = _jagged_edge(w, max(6.0, min(w, h) * 0.026), seed)
        bot_e = _jagged_edge(w, max(6.0, min(w, h) * 0.026), seed + 1)
        lft_e = _jagged_edge(h, max(5.0, min(w, h) * 0.022), seed + 2)
        rgt_e = _jagged_edge(h, max(5.0, min(w, h) * 0.022), seed + 3)
        pts = []
        step = max(4, w // 90)
        for x in range(0, w, step):
            pts.append((pad + x, pad - expand + top_e[x]))
        pts.append((pad + w + expand, pad - expand + top_e[-1]))
        step_y = max(4, h // 60)
        for y in range(0, h, step_y):
            pts.append((pad + w + expand + rgt_e[y], pad + y))
        pts.append((pad + w + expand, pad + h + expand + bot_e[-1]))
        for x in range(w - 1, -1, -step):
            pts.append((pad + x, pad + h + expand + bot_e[x]))
        pts.append((pad - expand, pad + h + expand + bot_e[0]))
        for y in range(h - 1, -1, -step_y):
            pts.append((pad - expand + lft_e[y], pad + y))
        return pts
    return None


def _draw_shape_mask(cw: int, ch: int, w: int, h: int, pad: int, shape: str,
                     expand: float = 0.0, seed: int = 11) -> Image.Image:
    m = Image.new("L", (cw, ch), 0)
    md = ImageDraw.Draw(m)
    poly = _shape_polygon(w, h, shape, pad=pad, expand=expand, seed=seed)
    if poly is not None:
        md.polygon(poly, fill=255)
        return m
    x1, y1 = pad - expand, pad - expand
    x2, y2 = pad + w + expand, pad + h + expand
    if shape == "circle":
        md.ellipse([x1, y1, x2, y2], fill=255)
    elif shape == "arch":
        rad = (x2 - x1) / 2.0
        md.ellipse([x1, y1, x2, y1 + rad * 2], fill=255)
        md.rectangle([x1, y1 + rad, x2, y2], fill=255)
    elif shape == "pill":
        md.rounded_rectangle([x1, y1, x2, y2], radius=min(x2 - x1, y2 - y1) / 2.0, fill=255)
    else:
        md.rectangle([x1, y1, x2, y2], fill=255)
    return m


def shaped_clipping(img: Image.Image, shape: str = "wafer", rim_px: int = 6,
                    rim_color: tuple[int, int, int] = PALETTE["paper_hi"],
                    shadow: bool = True, seed: int = 11) -> Image.Image:
    """Wrap any image in a circle, hex, octagon, wafer, arch, pill, diamond, torn, or rect cutout.

    Automatically preserves real alpha cutouts (e.g. transparent portrait/logo PNGs)!
    """
    src = img.convert("RGBA")
    w, h = src.size
    shape = (shape or "rect").lower()
    if shape not in SHAPES:
        shape = "rect"
    # Preserve real transparent portrait/logo silhouettes if present
    extrema = src.split()[-1].getextrema()
    has_real_alpha = extrema is not None and extrema[0] < 240
    if has_real_alpha and shape in ("auto", "cutout"):
        return make_stroke_echo(src, stroke_px=max(4, rim_px), stroke_color=rim_color)

    pad = rim_px + (20 if shadow else 8) + (14 if shape in ("torn", "wafer") else 2)
    cw, ch = w + pad * 2, h + pad * 2
    # Render mask at 1x cleanly (smooth anti-aliased edge via slight blur threshold? fast crisp draw)
    outer_m = _draw_shape_mask(cw, ch, w, h, pad, shape, expand=rim_px, seed=seed)
    inner_m = _draw_shape_mask(cw, ch, w, h, pad, shape, expand=-0.5, seed=seed)

    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", (cw, ch), (6, 8, 12, 130))
        out.paste(sh, (7, 11), outer_m.filter(ImageFilter.GaussianBlur(9)))
    rim_layer = Image.new("RGBA", (cw, ch), (*rim_color, 255))
    out.paste(rim_layer, (0, 0), outer_m)
    src_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    src_layer.paste(src, (pad, pad))
    if has_real_alpha:
        eff_m = Image.fromarray(np.minimum(np.asarray(inner_m), np.asarray(src_layer.split()[-1])))
        out.paste(src_layer, (0, 0), eff_m)
    else:
        out.paste(src_layer, (0, 0), inner_m)
    return out


def draw_editorial_frame(d: ImageDraw.ImageDraw, w: int, h: int, s: float,
                         is_dark: bool = True, accent: tuple[int, int, int] | None = None):
    """Subtle poster hairline border & corner registration marks."""
    pad = int(28 * s)
    col = (54, 62, 74) if is_dark else (182, 178, 168)
    d.rectangle([pad, pad, w - pad, h - pad], outline=col, width=1)
    tick = int(22 * s)
    tcol = accent if accent else ((215, 220, 228) if is_dark else (60, 64, 72))
    for cx, cy, sx, sy in [(pad, pad, 1, 1), (w - pad, pad, -1, 1), (pad, h - pad, 1, -1), (w - pad, h - pad, -1, -1)]:
        d.line([(cx, cy), (cx + sx * tick, cy)], fill=tcol, width=max(2, int(2.5 * s)))
        d.line([(cx, cy), (cx, cy + sy * tick)], fill=tcol, width=max(2, int(2.5 * s)))


def draw_grid_bg(w: int, h: int, bg: tuple[int, int, int], line_col: tuple[int, int, int],
                 step: int = 64, paper_tex: bool = False) -> Image.Image:
    img = make_paper_texture(w, h, bg) if paper_tex else Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=line_col, width=1)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=line_col, width=1)
    # Subtle major crosshair ticks
    maj = step * 4
    tick_col = tuple(min(255, c + 18) if bg[0] < 128 else max(0, c - 28) for c in line_col)
    for x in range(0, w, maj):
        for y in range(0, h, maj):
            d.line([(x - 7, y), (x + 7, y)], fill=tick_col, width=1)
            d.line([(x, y - 7), (x, y + 7)], fill=tick_col, width=1)
    return img


def make_vignette(w: int, h: int, strength: float = 0.55) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.55)
    ny = (yy - h * 0.5) / (h * 0.6)
    r2 = nx * nx + ny * ny
    mask = 1.0 - np.clip(r2 * strength, 0.0, 0.78)
    return mask[:, :, None]


def draw_marquee_box(d: ImageDraw.ImageDraw, box: tuple[int, int, int, int],
                     color: tuple[int, int, int] = (246, 246, 244), width: int = 2,
                     handle: int = 7, corner_tag: tuple[int, int, int] | None = None):
    x1, y1, x2, y2 = box
    d.rectangle([x1, y1, x2, y2], outline=color, width=width)
    mx, my = (x1 + x2) // 2, (y1 + y2) // 2
    for px, py in [(x1, y1), (x2, y1), (x1, y2), (x2, y2), (mx, y1), (mx, y2), (x1, my), (x2, my)]:
        d.rectangle([px - handle, py - handle, px + handle, py + handle], fill=color, outline=(0, 0, 0), width=1)
    if corner_tag:
        d.rectangle([x1, y1, x1 + min(42, max(16, (x2 - x1) // 6)), y1 + 10], fill=corner_tag)


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines, cur = [], ""
    for wd in words:
        cand = (cur + " " + wd).strip()
        if draw.textlength(cand, font=font) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def draw_text_centered(d: ImageDraw.ImageDraw, cx: int, cy: int, text: str,
                       font: ImageFont.FreeTypeFont, fill: tuple[int, int, int]):
    f_use = pick_font_for_text(font, text)
    bbox = d.textbbox((0, 0), text, font=f_use)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text((cx - tw / 2 - bbox[0], cy - th / 2 - bbox[1]), text, font=f_use, fill=fill)


# ---------------------------------------------------------------------------
# TTS & Word Timing (edge-tts with graceful fallback)
# ---------------------------------------------------------------------------
async def _synth_edge(text: str, out_mp3: Path, voice: str, rate: str, pitch: str = "+0Hz") -> list[dict[str, Any]]:
    import edge_tts
    # edge-tts 7+ defaults to SentenceBoundary; explicitly request WordBoundary for true neural sync!
    try:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    words: list[dict[str, Any]] = []
    with open(out_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({
                    "word": chunk["text"],
                    "start": chunk["offset"] / 1e7,
                    "end": (chunk["offset"] + chunk["duration"]) / 1e7,
                })
    return words


def probe_duration(path: Path) -> float:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=15,
        )
        return float(r.stdout.strip() or 0.0)
    except Exception:
        return 0.0


_LAST_OFFLINE_TTS_ERROR = ""


def _synth_offline(text: str, out_wav: Path, rate_str: str = "+0%") -> bool:
    """Zero-internet local OS speech fallback: Windows SAPI, macOS say, or Linux espeak-ng/espeak."""
    global _LAST_OFFLINE_TTS_ERROR
    _LAST_OFFLINE_TTS_ERROR = ""
    try:
        pct = int(str(rate_str).replace("%", "").replace("+", "").strip() or "0")
    except Exception:
        pct = 0
    try:
        if sys.platform.startswith("win"):
            sapi_rate = max(-10, min(10, int(round(pct / 10.0))))
            # Pass text safely via env var to prevent PowerShell quoting/injection issues
            ps = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.Rate = {sapi_rate}; "
                "$s.SetOutputToWaveFile($env:KNIT_TTS_OUT); "
                "$s.Speak($env:KNIT_TTS_TXT); "
                "$s.Dispose()"
            )
            env = {**os.environ, "KNIT_TTS_OUT": str(out_wav), "KNIT_TTS_TXT": text}
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                               capture_output=True, text=True, timeout=45, env=env)
            ok = r.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 1000
            if not ok:
                err_txt = (r.stderr or r.stdout or "empty output").strip().splitlines()
                _LAST_OFFLINE_TTS_ERROR = f"Windows SAPI failed ({err_txt[-1] if err_txt else 'no output'})"
            return ok
        if sys.platform == "darwin":
            if not shutil.which("say"):
                _LAST_OFFLINE_TTS_ERROR = "macOS 'say' binary not found on PATH"
                return False
            wpm = max(110, min(260, int(round(175 * (1.0 + pct / 100.0)))))
            aiff = out_wav.with_suffix(".aiff")
            r = subprocess.run(["say", "-r", str(wpm), "-o", str(aiff), text], capture_output=True, text=True, timeout=45)
            if r.returncode == 0 and aiff.exists() and shutil.which("ffmpeg"):
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(aiff), str(out_wav)], capture_output=True)
                try:
                    aiff.unlink()
                except Exception:
                    pass
                ok = out_wav.exists() and out_wav.stat().st_size > 1000
                if not ok:
                    _LAST_OFFLINE_TTS_ERROR = "macOS 'say' produced empty WAV after ffmpeg conversion"
                return ok
            _LAST_OFFLINE_TTS_ERROR = f"macOS 'say' failed ({(r.stderr or 'unknown error').strip()[:120]})"
            return False
        for bin_name in ("espeak-ng", "espeak"):
            if shutil.which(bin_name):
                wpm = max(110, min(260, int(round(165 * (1.0 + pct / 100.0)))))
                r = subprocess.run([bin_name, "-s", str(wpm), "-w", str(out_wav), text], capture_output=True, text=True, timeout=45)
                ok = r.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 1000
                if not ok:
                    _LAST_OFFLINE_TTS_ERROR = f"'{bin_name}' exited {r.returncode} ({(r.stderr or 'no output').strip()[:120]})"
                return ok
        _LAST_OFFLINE_TTS_ERROR = "offline TTS unavailable: neither 'espeak-ng' nor 'espeak' found on PATH"
    except Exception as e:
        _LAST_OFFLINE_TTS_ERROR = f"offline TTS error: {e}"
        return False
    return False


def synthesize_scene_audio(scenes: list[dict], work_dir: Path, voice: str, rate: str,
                           use_tts: bool, vibe: str = "curiosity",
                           ref_profile: dict[str, Any] | None = None,
                           explicit_rate: bool = False,
                           tts_engine: str = "auto",
                           narration_lang: str = "en",
                           subtitle_lang: str = "en") -> list[dict]:
    """Attach audio_path, word timings, behavioral prosody, tts_status, and duration per scene.

    tts_engine:
      auto    -> try edge-tts (3 retries), then fall back to local offline OS TTS
      edge    -> edge-tts only (no offline fallback)
      offline -> local OS TTS only (zero internet required)
      none    -> silent timing estimate
    """
    audio_dir = work_dir / "tts"
    audio_dir.mkdir(parents=True, exist_ok=True)
    if not use_tts:
        tts_engine = "none"
    base_rate = None
    base_pitch = None
    if ref_profile:
        base_rate = ref_profile.get("suggested_rate")
        base_pitch = ref_profile.get("suggested_pitch")
    if explicit_rate:
        try:
            base_rate = int(str(rate).replace("%", "").replace("+", "").strip())
        except Exception:
            pass

    LANG_VOICES = {
        "en": "en-US-AndrewMultilingualNeural",
        "en-in": "en-IN-PrabhatNeural",
        "hinglish": "en-IN-PrabhatNeural",
        "hi": "hi-IN-MadhurNeural",
        "es": "es-ES-AlvaroNeural",
        "fr": "fr-FR-HenriNeural",
        "de": "de-DE-ConradNeural",
        "pt": "pt-BR-AntonioNeural",
        "it": "it-IT-DiegoNeural",
        "ja": "ja-JP-KeitaNeural",
        "ko": "ko-KR-InJoonNeural",
        "zh": "zh-CN-YunxiNeural",
        "ar": "ar-EG-ShakirNeural",
        "ru": "ru-RU-DmitryNeural",
        "bn": "bn-IN-BashkarNeural",
        "ta": "ta-IN-ValluvarNeural",
        "te": "te-IN-MohanNeural",
        "mr": "mr-IN-ManoharNeural",
    }

    def _project_subtitle_words(sub_text: str, spoken_words: list[dict[str, Any]], fallback_dur: float) -> list[dict[str, Any]]:
        toks = sub_text.split()
        if not toks:
            return spoken_words
        t0 = float(spoken_words[0]["start"]) if spoken_words else 0.0
        t1 = float(spoken_words[-1]["end"]) if spoken_words else max(0.4, fallback_dur)
        span = max(0.4, t1 - t0)
        dt = span / len(toks)
        return [{"word": w, "start": t0 + j * dt, "end": t0 + (j + 1) * dt} for j, w in enumerate(toks)]

    results = []
    total_sc = len(scenes)
    for i, sc in enumerate(scenes):
        narr = (sc.get("narration") or "").strip()
        sub_en = str(sc.get("subtitle_en") or sc.get("caption_text") or "").strip()
        sc_lang = str(sc.get("narration_lang") or narration_lang or "en").lower().strip()
        sc_voice = str(sc.get("tts_voice") or (LANG_VOICES.get(sc_lang, voice) if (sc_lang != "en" and voice == "en-US-AndrewMultilingualNeural") else voice))
        explicit_dur = sc.get("duration")
        s_rate, s_pitch, tail_pause = av.beat_prosody(vibe, sc, i, total_sc,
                                                      base_rate=base_rate, base_pitch=base_pitch)
        if sc.get("voice_rate"):
            s_rate = sc["voice_rate"]
        if sc.get("voice_pitch"):
            s_pitch = sc["voice_pitch"]
        rec: dict[str, Any] = {
            "audio": None, "words": [], "duration": float(explicit_dur or 3.5),
            "prosody": f"{s_rate} {s_pitch}", "tts_status": "none",
        }

        def _estimate_words(dur_val: float) -> list[dict[str, Any]]:
            toks = narr.split()
            dt = dur_val / max(1, len(toks))
            return [{"word": w, "start": j * dt, "end": (j + 1) * dt} for j, w in enumerate(toks)]

        if narr and tts_engine != "none":
            import hashlib
            hkey = hashlib.md5(f"wb|{tts_engine}|{sc_voice}|{s_rate}|{s_pitch}|{narr}".encode("utf-8")).hexdigest()[:10]
            mp3 = audio_dir / f"s{i:02d}_{hkey}.mp3"
            off_wav = audio_dir / f"s{i:02d}_{hkey}_off.wav"
            meta_json = audio_dir / f"s{i:02d}_{hkey}.json"
            synthesized = False

            edge_err = ""
            # 1) Try edge-tts (unless offline-only)
            if tts_engine in ("auto", "edge"):
                try:
                    words = []
                    last_err = None
                    if mp3.exists() and meta_json.exists() and mp3.stat().st_size > 500:
                        words = json.loads(meta_json.read_text(encoding="utf-8"))
                    else:
                        import time
                        for attempt in range(3):
                            try:
                                p_try = s_pitch if attempt < 2 else "+0Hz"
                                words = asyncio.run(_synth_edge(narr, mp3, voice=sc_voice, rate=s_rate, pitch=p_try))
                                if mp3.exists() and mp3.stat().st_size > 500:
                                    meta_json.write_text(json.dumps(words), encoding="utf-8")
                                    break
                            except Exception as ex:
                                last_err = ex
                                time.sleep(0.8 * (attempt + 1))
                        else:
                            if last_err:
                                raise last_err
                    dur = probe_duration(mp3)
                    if dur > 0.2:
                        if not words:
                            words = _estimate_words(dur)
                            meta_json.write_text(json.dumps(words), encoding="utf-8")
                        rec["audio"] = mp3
                        rec["words"] = words
                        rec["duration"] = max(float(explicit_dur or 0.0), dur + tail_pause)
                        rec["tts_status"] = "edge"
                        synthesized = True
                except Exception as e:
                    edge_err = str(e).strip()[:160]
                    print(f"  [tts edge fail scene {i+1}] {e}", file=sys.stderr)

            # 2) Offline OS TTS fallback (auto or offline-only)
            if not synthesized and tts_engine in ("auto", "offline"):
                if off_wav.exists() and off_wav.stat().st_size > 1000:
                    ok_off = True
                else:
                    ok_off = _synth_offline(narr, off_wav, s_rate)
                if ok_off:
                    dur = probe_duration(off_wav)
                    if dur > 0.2:
                        rec["audio"] = off_wav
                        rec["words"] = _estimate_words(dur)
                        rec["duration"] = max(float(explicit_dur or 0.0), dur + tail_pause)
                        rec["tts_status"] = "offline"
                        synthesized = True

            # 3) Loud silent-fallback marker with exact failing engine & reason!
            if not synthesized:
                rec["tts_status"] = "silent_fallback"
                reasons = []
                if tts_engine in ("auto", "edge"):
                    reasons.append(f"edge-tts failed: {edge_err}" if edge_err else "edge-tts failed")
                if tts_engine in ("auto", "offline"):
                    reasons.append(_LAST_OFFLINE_TTS_ERROR or "offline OS TTS failed")
                rec["tts_error"] = "; ".join(reasons) or f"engine '{tts_engine}' produced no audio"
                est_dur = max(float(explicit_dur or 0.0), max(2.2, len(narr.split()) / 2.8))
                rec["duration"] = est_dur
                rec["words"] = _estimate_words(est_dur)
                print(f"  [TTS_SILENT_FALLBACK scene {i+1}] {rec['tts_error']}", file=sys.stderr)
        elif narr:
            est_dur = max(float(explicit_dur or 0.0), max(2.2, len(narr.split()) / 2.7))
            rec["duration"] = est_dur
            rec["words"] = _estimate_words(est_dur)
        # English-only subtitle default: display subtitle_en / caption_text synced to spoken TTS audio!
        if str(subtitle_lang or "en").lower() != "match" and sub_en:
            rec["words"] = _project_subtitle_words(sub_en, rec.get("words") or [], rec["duration"])
            rec["subtitle_lang"] = "en"
        else:
            rec["subtitle_lang"] = str(subtitle_lang or "en").lower()
        results.append(rec)
    return results


# ---------------------------------------------------------------------------
# Procedural SFX + ambient documentary bed
# ---------------------------------------------------------------------------
MODULES_DIR = Path(__file__).resolve().parent.parent / "modules"


def load_module(name: str) -> dict[str, Any]:
    """Load an addressable Knit module from modules/<name>.json."""
    p = MODULES_DIR / f"{name}.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return {}


LAYOUTS_MOD = load_module("layouts")
ANIMATIONS_MOD = load_module("animations")
BACKDROPS_MOD = load_module("backdrops")
TRANSITIONS_MOD = load_module("transitions")
CAROUSELS_MOD = load_module("carousels")
COLOR_MOD = load_module("color_science")


def resolve_aspect(raw: str | None) -> str:
    s = str(raw or "16:9").strip().lower()
    aliases = LAYOUTS_MOD.get("aliases") or {
        "horizontal": "16:9", "landscape": "16:9",
        "vertical": "9:16", "portrait": "9:16",
        "feed": "4:5", "square": "1:1",
    }
    resolved = aliases.get(s, s)
    if resolved not in ("16:9", "9:16", "4:5", "1:1"):
        raise ValueError(
            f"Unsupported aspect ratio '{raw}'. Valid options: 16:9 (landscape/horizontal), "
            "9:16 (portrait/vertical), 4:5 (feed), 1:1 (square)."
        )
    return resolved


def get_layout(aspect: str) -> dict[str, Any]:
    fmts = LAYOUTS_MOD.get("formats") or {}
    return fmts.get(aspect) or fmts.get("16:9") or {
        "safe_box": {"left": 0.10, "right": 0.90, "top": 0.10, "bottom": 0.87},
        "caption_y": 0.835, "caption_max_w": 0.76, "caption_center_x": 0.50,
    }


def draw_safe_zone_overlay(frame: np.ndarray, layout: dict[str, Any]) -> np.ndarray:
    """Preview-only debug overlay marking UI danger zones & universal safe box."""
    h, w, _ = frame.shape
    sb = layout.get("safe_box", {"left": 0.10, "right": 0.90, "top": 0.10, "bottom": 0.87})
    x1, x2 = int(w * sb["left"]), int(w * sb["right"])
    y1, y2 = int(h * sb["top"]), int(h * sb["bottom"])
    img = Image.fromarray(frame).convert("RGBA")
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    # Translucent red wash over blocked platform UI zones
    d.rectangle([0, 0, w, y1], fill=(220, 40, 50, 58))
    d.rectangle([0, y2, w, h], fill=(220, 40, 50, 58))
    d.rectangle([0, y1, x1, y2], fill=(220, 40, 50, 58))
    d.rectangle([x2, y1, w, y2], fill=(220, 40, 50, 58))
    # Bright green safe box + dialogue anchor guide
    d.rectangle([x1, y1, x2, y2], outline=(118, 255, 80, 220), width=3)
    cy = int(h * layout.get("caption_y", 0.835))
    d.line([(x1, cy), (x2, cy)], fill=(255, 224, 48, 200), width=2)
    f = get_font("mono", max(14, int(min(w, h) * 0.02)))
    d.text((x1 + 10, y1 + 8), "SAFE BOX", fill=(118, 255, 80, 240), font=f)
    d.text((x1 + 10, cy - max(18, int(min(w, h) * 0.026))), "DIALOGUE ZONE", fill=(255, 224, 48, 240), font=f)
    return np.asarray(Image.alpha_composite(img, ov).convert("RGB"), dtype=np.uint8)


PRESETS_DIR = Path(__file__).resolve().parent.parent / "presets"

PLATFORM_EXPORTS: dict[str, dict[str, Any]] = {
    "youtube": {"aspect": "16:9", "v_args": ["-preset", "medium", "-crf", "18"], "a_bitrate": "192k"},
    "reel":    {"aspect": "9:16", "v_args": ["-preset", "fast", "-crf", "22", "-maxrate", "8000k", "-bufsize", "16000k"], "a_bitrate": "128k"},
    "tiktok":  {"aspect": "9:16", "v_args": ["-preset", "fast", "-crf", "22", "-maxrate", "6000k", "-bufsize", "12000k"], "a_bitrate": "128k"},
    "x":       {"aspect": "16:9", "v_args": ["-preset", "fast", "-crf", "22", "-maxrate", "5000k", "-bufsize", "10000k"], "a_bitrate": "128k"},
    "web":     {"aspect": "16:9", "v_args": ["-preset", "fast", "-crf", "23", "-maxrate", "4000k", "-bufsize", "8000k"], "a_bitrate": "128k"},
}


def load_preset(name: str | None) -> dict[str, Any]:
    if not name:
        return {}
    p = PRESETS_DIR / f"{name.lower().replace('-', '_')}.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return {}


_HW_ENCODER_PROBED = False
_HW_ENCODER_CACHE: str | None = None
_WARNED_HW_ENCODERS: set[str] = set()


def detect_hw_encoder() -> str | None:
    """Detect & probe fastest working H.264 hardware encoder once (dedupes warnings, falls back to libx264)."""
    global _HW_ENCODER_PROBED, _HW_ENCODER_CACHE
    if _HW_ENCODER_PROBED:
        return _HW_ENCODER_CACHE
    _HW_ENCODER_PROBED = True
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=8).stdout
    except Exception:
        _HW_ENCODER_CACHE = None
        return None
    for enc in ("h264_nvenc", "h264_videotoolbox", "h264_qsv", "h264_amf"):
        if enc not in out:
            continue
        # Live 1-frame probe catches encoders compiled into ffmpeg without working GPU/CUDA drivers!
        try:
            probe = subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
                 "-frames:v", "1", "-c:v", enc, "-f", "null", "-"],
                capture_output=True, text=True, timeout=8,
            )
            if probe.returncode == 0:
                _HW_ENCODER_CACHE = enc
                return enc
            if enc not in _WARNED_HW_ENCODERS:
                _WARNED_HW_ENCODERS.add(enc)
                raw_err = (probe.stderr or "").lower()
                if any(k in raw_err for k in ("libcuda", "nvenc", "cuda", "nvidia")):
                    reason = "CUDA/NVENC driver unavailable"
                elif "videotoolbox" in raw_err:
                    reason = "VideoToolbox unavailable"
                elif "qsv" in raw_err or "mfx" in raw_err:
                    reason = "Intel QuickSync unavailable"
                elif "amf" in raw_err:
                    reason = "AMD AMF unavailable"
                else:
                    reason = "encoder probe failed"
                print(f"  [warn] Hardware encoder '{enc}' unavailable ({reason}); falling back cleanly.", file=sys.stderr)
        except Exception:
            if enc not in _WARNED_HW_ENCODERS:
                _WARNED_HW_ENCODERS.add(enc)
                print(f"  [warn] Hardware encoder '{enc}' unavailable (probe timed out or errored); falling back cleanly.", file=sys.stderr)
    _HW_ENCODER_CACHE = None
    return None


def _fmt_srt_time(s: float) -> str:
    ms = int(round(max(0.0, s) * 1000.0))
    hh, rem = divmod(ms, 3_600_000)
    mm, rem = divmod(rem, 60_000)
    ss, mmm = divmod(rem, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d},{mmm:03d}"


def write_srt(out_srt: Path, scene_starts: list[float], tts_recs: list[dict],
              max_words: int = 6, max_chars: int = 38) -> None:
    """Export clean toggleable .srt sidecar subtitles (for YouTube CC & post-editing)."""
    lines: list[str] = []
    cue = 1
    for t0, rec in zip(scene_starts, tts_recs):
        words = rec.get("words") or []
        if not words:
            continue
        for a, b in build_caption_pages(words, max_words=max_words, max_dur_s=2.2, max_chars=max_chars):
            st = t0 + words[a]["start"]
            en = t0 + max(words[a]["start"] + 0.35, words[b - 1]["end"])
            txt = " ".join(w["word"] for w in words[a:b])
            lines.append(f"{cue}\n{_fmt_srt_time(st)} --> {_fmt_srt_time(en)}\n{txt}\n")
            cue += 1
    out_srt.write_text("\n".join(lines), encoding="utf-8")


def measure_loudnorm(wav_path: Path) -> str:
    """First pass of two-pass ffmpeg loudnorm + hard -1.5 dBFS limiter (zero AAC inter-sample clipping!)."""
    lim = "alimiter=limit=0.84:attack=5:release=50:level=false"
    try:
        r = subprocess.run(
            ["ffmpeg", "-i", str(wav_path), "-af", "loudnorm=I=-16:TP=-2.0:LRA=11:print_format=json",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=30,
        )
        txt = r.stderr
        i0, i1 = txt.rfind("{"), txt.rfind("}")
        if i0 >= 0 and i1 > i0:
            m = json.loads(txt[i0:i1 + 1])
            vals = [float(m["input_i"]), float(m["input_tp"]), float(m["input_lra"]),
                    float(m["input_thresh"]), float(m["target_offset"])]
            if all(math.isfinite(v) for v in vals) and vals[0] > -70.0:
                return (f"loudnorm=I=-16:TP=-2.0:LRA=11:measured_I={m['input_i']}:"
                        f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
                        f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,{lim}")
            return "anull"
    except Exception:
        pass
    return f"loudnorm=I=-16:TP=-2.0:LRA=11,{lim}"


def build_audio_track(out_wav: Path, total_dur: float, scene_starts: list[float],
                      scene_meta: list[dict], tts_recs: list[dict],
                      enable_sfx: bool = True, enable_bed: bool = True,
                      vibe: str = "curiosity", music_track: Path | None = None,
                      ref_profile: dict[str, Any] | None = None) -> None:
    sr = 48000
    n = max(sr, int(total_dur * sr) + sr // 2)
    voice_bus = np.zeros(n, dtype=np.float32)
    sfx_l = np.zeros(n, dtype=np.float32)
    sfx_r = np.zeros(n, dtype=np.float32)

    # 1. Narration bus (center-anchored so speech stays razor-focused!)
    for t0, rec in zip(scene_starts, tts_recs):
        ap = rec.get("audio")
        if not ap or not Path(ap).exists():
            continue
        tmp_wav = Path(ap).with_name(Path(ap).stem + "_48k.wav")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(ap), "-ac", "1", "-ar", str(sr), str(tmp_wav)],
            check=False,
        )
        if not tmp_wav.exists():
            continue
        try:
            with wave.open(str(tmp_wav), "rb") as w:
                pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
            i0 = int(t0 * sr)
            i1 = min(n, i0 + len(pcm))
            if i1 > i0:
                voice_bus[i0:i1] += pcm[: i1 - i0] * 0.96
        except Exception:
            pass

    # 2. Vibe-adapted music track (remixed from user track) OR vibe-synthesized procedural bed
    bed = np.zeros(n, dtype=np.float32)
    if enable_bed:
        remixed = av.load_remixed_track(music_track, n, sr, total_dur, vibe) if music_track else None
        if remixed is not None:
            bed = remixed
            duck_db = av.VIBE_PROFILES.get(vibe, av.VIBE_PROFILES["curiosity"])["duck_db"]
            bed = av.apply_sidechain_duck(bed, voice_bus, sr, duck_db=duck_db)
        else:
            bed = av.build_vibe_bed(n, sr, total_dur, vibe, ref_profile=ref_profile)
            bed = av.apply_sidechain_duck(bed, voice_bus, sr, duck_db=-8.0)

    # 3. Stereo-panned transition SFX snapped to cut frames
    if enable_sfx:
        rng = np.random.default_rng(42)

        def add_wave(start_s: float, sig: np.ndarray, gain: float = 1.0, pan: float = 0.0):
            i0 = int(max(0, start_s * sr))
            i1 = min(n, i0 + len(sig))
            if i1 > i0:
                chunk = sig[: i1 - i0] * gain
                lg = math.cos((pan + 1.0) * math.pi / 4.0)
                rg = math.sin((pan + 1.0) * math.pi / 4.0)
                sfx_l[i0:i1] += chunk * lg * 1.414
                sfx_r[i0:i1] += chunk * rg * 1.414

        for idx, (t0, sc) in enumerate(zip(scene_starts, scene_meta)):
            if idx == 0:
                lt = np.linspace(0, 0.35, int(0.35 * sr), endpoint=False)
                add_wave(0.02, np.sin(2 * np.pi * (85 * np.exp(-lt * 6)) * lt) * np.exp(-lt * 8), 0.16)
                continue
            tr = sc.get("transition", "split_invert")
            pan_dir = -0.55 if "left" in tr else (0.55 if "right" in tr else 0.0)
            if tr in ("split_invert", "whip_left", "whip_right", "stretch_cut", "ink_splatter", "torn_wipe",
                      "push_left", "push_up", "zoom_blur"):
                dur = 0.24
                lt = np.linspace(0, dur, int(dur * sr), endpoint=False)
                noise = rng.normal(0, 1, len(lt)).astype(np.float32)
                k = 6 if tr == "torn_wipe" else 18
                smooth = np.convolve(noise, np.ones(k) / k, mode="same")
                whoosh = smooth * np.sin(np.pi * lt / dur) ** 1.4
                sub = np.sin(2 * np.pi * (110 * np.exp(-lt * 9)) * lt) * np.exp(-lt * 12)
                add_wave(max(0.0, t0 - 0.10), whoosh, 0.22 if tr == "torn_wipe" else 0.26, pan=pan_dir)
                add_wave(t0, sub, 0.15, pan=0.0)
            elif tr == "glitch_invert":
                dur = 0.14
                lt = np.linspace(0, dur, int(dur * sr), endpoint=False)
                chirp = np.sign(np.sin(2 * np.pi * (320 + 1800 * lt / dur) * lt)) * np.exp(-lt * 18)
                add_wave(t0 - 0.02, chirp.astype(np.float32), 0.08, pan=0.25)
            elif tr == "flash_white":
                dur = 0.10
                lt = np.linspace(0, dur, int(dur * sr), endpoint=False)
                tick = np.sin(2 * np.pi * 1200 * lt) * np.exp(-lt * 35)
                add_wave(t0, tick.astype(np.float32), 0.10, pan=0.0)

            if sc.get("type") in ("stat_slam", "tile_slam"):
                dur = 0.42
                lt = np.linspace(0, dur, int(dur * sr), endpoint=False)
                boom = np.sin(2 * np.pi * (95 * np.exp(-lt * 7)) * lt) * np.exp(-lt * 7)
                add_wave(t0 + 0.02, boom.astype(np.float32), 0.22, pan=0.0)

    # Subtle Haas stereo widening on music bed (~11 ms offset on R) while voice stays dead-center!
    shift = int(0.011 * sr)
    bed_r = np.roll(bed, shift)
    bed_r[:shift] = 0.0
    left = voice_bus + bed + sfx_l
    right = voice_bus + bed_r + sfx_r
    stereo = np.stack([left, right], axis=1)
    peak = float(np.max(np.abs(stereo))) if stereo.size else 1.0
    if peak > 0.95:
        stereo = np.tanh(stereo / peak * 1.15) * 0.92
    pcm16 = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm16.tobytes())


# ---------------------------------------------------------------------------
# Scene Renderers (returns RGB numpy uint8 array HxWx3)
# ---------------------------------------------------------------------------
class Renderer:
    def __init__(self, w: int, h: int, fps: int, assets: AssetCache, global_accent: str = "green",
                 preset: dict[str, Any] | None = None, layout: dict[str, Any] | None = None,
                 show_safe_zones: bool = False, color_grade: str | None = None):
        self.w = w
        self.h = h
        self.fps = fps
        self.assets = assets
        self.global_accent = global_accent
        self.preset = preset or {}
        self.layout = layout or get_layout("9:16" if h > w else "16:9")
        self.show_safe_zones = show_safe_zones
        gc_raw = str(color_grade or "").strip().lower()
        if gc_raw and gc_raw != "none":
            cg = _load_extra("color_grade")
            g_name, g_cfg = cg.resolve_grade_profile(color_grade, preset_name=self.preset.get("name"))
            self.grader = cg.ColorGrader(g_name, g_cfg)
        else:
            self.grader = None
        self.s = min(w / 1920.0, h / 1080.0)  # Scale factor relative to 1080p
        self.is_vertical = h > w
        vig_strength = float(self.preset.get("vignette", 0.45))
        self.vig = make_vignette(w, h, vig_strength)
        self.use_grain = bool(self.preset.get("grain", True))
        self.use_frame_border = bool(self.preset.get("frame_border", True))
        self.wiggle_amp = float(self.preset.get("wiggle", 0.0))
        self.sudden_breaks = bool(self.preset.get("sudden_breaks", False))
        self.cap_max_words = int(self.preset.get("caption_max_words", 6))
        self.cap_max_chars = int(self.preset.get("caption_max_chars", 38))
        self.dark_grid = draw_grid_bg(w, h, PALETTE["blueprint"], (24, 34, 48), int(64 * self.s), paper_tex=False)
        self.paper_grid = draw_grid_bg(w, h, PALETTE["paper"], (210, 206, 196), int(64 * self.s), paper_tex=True)
        self.paper_bg = make_paper_texture(w, h, PALETTE["paper"], seed=19)
        self._img_cache: dict[tuple, Image.Image] = {}
        self.rng = np.random.default_rng(1234)
        # Precompute subtle full-res film grain (int16) & vignette once for fast per-frame finish
        self._grain = self.rng.integers(-4, 5, (h, w, 1), dtype=np.int16)
        self._vig_u8 = np.clip(self.vig * 255.0, 0, 255).astype(np.uint8)
        self._vig_3 = np.repeat(self._vig_u8, 3, axis=2)

    def _cached(self, key: tuple, builder):
        if key not in self._img_cache:
            self._img_cache[key] = builder()
        return self._img_cache[key]

    def _finish(self, img: Image.Image, add_vig: bool = False, grain: bool = True) -> np.ndarray:
        arr = np.asarray(img.convert("RGB"), dtype=np.uint8)
        if add_vig:
            arr = cv2.multiply(arr, self._vig_3, scale=1.0 / 255.0)
        if grain and self.use_grain:
            arr = np.clip(arr.astype(np.int16) + self._grain, 0, 255).astype(np.uint8)
        return arr

    def render_scene(self, sc: dict, t: float, dur: float, words: list[dict],
                     show_captions: bool = True) -> np.ndarray:
        stype = sc.get("type", "media_showcase")
        p = clamp(t / max(0.001, dur))
        accent = resolve_accent(sc.get("accent") or self.global_accent)

        # Strip emoji from burned-in video text only (original emoji remain untouched in .srt subtitles!)
        disp_sc = sc
        for tk in ("title", "subtitle", "unit", "kicker", "badge", "source"):
            v = sc.get(tk)
            if isinstance(v, str) and has_unsupported_script(v) == "Emoji/Symbol":
                if disp_sc is sc:
                    disp_sc = dict(sc)
                disp_sc[tk] = _strip_emoji(v)

        fn = getattr(self, f"scene_{stype}", self.scene_media_showcase)
        frame = fn(disp_sc, t, p, dur, accent)

        if stype not in ("stat_slam", "media_showcase") and self.use_frame_border:
            # Crisp editorial poster border & registration marks
            f_img = Image.fromarray(frame)
            is_dark = stype not in ("article_highlight",) and not (
                stype == "diagram_flow" and sc.get("theme", "paper") == "paper"
            )
            draw_editorial_frame(ImageDraw.Draw(f_img), self.w, self.h, self.s, is_dark=is_dark,
                                 accent=accent if stype in ("title_echo", "halftone_dossier", "diagram_rays") else None)
            frame = np.asarray(f_img, dtype=np.uint8)

        # Funky preset signature: subtle high-speed micro-wiggle & sudden 2-frame freeze/punch breaks!
        if self.wiggle_amp > 0.0 and stype not in ("diagram_flow", "diagram_rays"):
            ang = math.sin(t * 9.5) * 1.15 * self.wiggle_amp
            dy = int(math.sin(t * 14.0) * 5.0 * self.s * self.wiggle_amp)
            zoom = 1.035
            if self.sudden_breaks and (0.48 < p < 0.515 or 0.80 < p < 0.835):
                # Sudden crisp zoom-punch break!
                zoom = 1.10
                ang = -ang * 1.6
            M = cv2.getRotationMatrix2D((self.w / 2.0, self.h / 2.0), ang, zoom)
            M[1, 2] += dy
            frame = cv2.warpAffine(frame, M, (self.w, self.h), flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_REFLECT_101)

        # Unified Rec.709 filmic color grading applied across renders, clips & backdrops (keeps captions crisp!)
        if self.grader is not None and self.grader.enabled:
            frame = self.grader.apply(frame)

        if show_captions and words and stype not in ("scramble_text",):
            frame = self._overlay_captions(frame, words, t, accent, scene=sc)
        if self.show_safe_zones:
            frame = draw_safe_zone_overlay(frame, self.layout)
        return frame

    def _overlay_captions(self, frame: np.ndarray, words: list[dict], t: float,
                          accent: tuple[int, int, int], scene: dict | None = None) -> np.ndarray:
        # Balanced, time-paced caption pages driven by modules/layouts.json (+ per-scene caption_y override!)
        active_idx = 0
        for i, wd in enumerate(words):
            if t >= wd["start"] - 0.04:
                active_idx = i
        pages = build_caption_pages(words, max_words=self.cap_max_words, max_dur_s=1.65,
                                    max_chars=self.cap_max_chars)
        start_i, end_i = next(((a, b) for a, b in pages if a <= active_idx < b), (0, len(words)))
        chunk = words[start_i:end_i]
        if not chunk:
            return frame

        img = Image.fromarray(frame).convert("RGBA")
        ov = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        fnt_px = int(33 * self.s * (1.42 if (self.is_vertical and self.wiggle_amp > 0) else 1.0))
        # Keep original emoji inside .srt; strip from burned-in caption pills so no blank boxes render!
        disp_words = [_strip_emoji(c["word"]) for c in chunk]
        chunk_text = " ".join(w for w in disp_words if w)
        fnt = pick_font_for_text(get_font("body", fnt_px), chunk_text)
        space = int(15 * self.s)

        def _word_w(word: str, font_obj: ImageFont.FreeTypeFont) -> float:
            if not word:
                return 0.0
            tl = d.textlength(word, font=font_obj)
            bb = d.textbbox((0, 0), word, font=font_obj)
            return max(tl, float(bb[2] - bb[0]))

        widths = [_word_w(w, fnt) for w in disp_words]
        total_w = sum(widths) + space * max(0, len([w for w in disp_words if w]) - 1)
        # Dynamic width guard derived directly from active layout safe zone!
        max_w = int(self.w * float(self.layout.get("caption_max_w", 0.76)))
        if total_w > max_w and total_w > 0:
            scale = max_w / total_w
            fnt = pick_font_for_text(get_font("body", max(18, int(fnt_px * scale))), chunk_text)
            space = int(space * scale)
            widths = [_word_w(w, fnt) for w in disp_words]
            total_w = sum(widths) + space * max(0, len([w for w in disp_words if w]) - 1)

        cap_y_frac = float((scene or {}).get("caption_y", self.layout.get("caption_y", 0.835)))
        cap_cx_frac = float((scene or {}).get("caption_x", self.layout.get("caption_center_x", 0.50)))
        y = int(self.h * cap_y_frac)
        box_h = int(46 * self.s * (1.18 if self.is_vertical else 1.0))
        x = int(self.w * cap_cx_frac - total_w / 2)
        # Clamp pill inside safe left/right bounds
        sb = self.layout.get("safe_box", {"left": 0.08, "right": 0.92})
        pad_x, pad_y = int(20 * self.s), int(10 * self.s)
        x = max(int(self.w * sb["left"]) + pad_x, min(int(self.w * sb["right"]) - total_w - pad_x, x))
        # Subtle contact shadow + translucent editorial pill backdrop
        d.rounded_rectangle([x - pad_x + 2, y - pad_y + 4, x + total_w + pad_x + 2, y + box_h + pad_y + 4],
                            radius=int(12 * self.s), fill=(0, 0, 0, 95))
        d.rounded_rectangle([x - pad_x, y - pad_y, x + total_w + pad_x, y + box_h + pad_y],
                            radius=int(12 * self.s), fill=(10, 12, 16, 218), outline=(255, 255, 255, 28), width=1)
        cur_x = x
        for j, c in enumerate(chunk):
            w_txt = disp_words[j]
            if not w_txt:
                continue
            is_act = (start_i + j) == active_idx
            tw = widths[j]
            if is_act:
                pop_p = ease_out_back(clamp((t - c["start"] + 0.04) / 0.16), 1.4)
                lift = int(-3 * self.s * pop_p)
                d.rounded_rectangle([cur_x - int(7 * self.s), y - int(2 * self.s) + lift,
                                     cur_x + tw + int(7 * self.s), y + box_h - int(2 * self.s) + lift],
                                    radius=int(7 * self.s), fill=(*accent, 245))
                lum = 0.299 * accent[0] + 0.587 * accent[1] + 0.114 * accent[2]
                tc = (10, 12, 16, 255) if lum > 140 else (255, 255, 255, 255)
                d.text((cur_x, y + int(2 * self.s) + lift), w_txt, font=fnt, fill=tc)
            else:
                d.text((cur_x, y + int(2 * self.s)), w_txt, font=fnt, fill=(236, 238, 242, 225))
            cur_x += tw + space
        return np.asarray(Image.alpha_composite(img, ov).convert("RGB"), dtype=np.uint8)

    # --- Scene 1: title_echo (V1 0:02, V2 0:04.5) — shaped echoes + unobstructed title ON TOP ---
    def scene_title_echo(self, sc, t, p, dur, accent):
        img = Image.new("RGBA", (self.w, self.h), (*PALETTE["dark"], 255))
        d = ImageDraw.Draw(img)
        # Subtle corner frame ticks
        pad = int(42 * self.s)
        d.line([(pad, pad), (pad + int(36 * self.s), pad)], fill=(65, 72, 84, 255), width=2)
        d.line([(pad, pad), (pad, pad + int(36 * self.s))], fill=(65, 72, 84, 255), width=2)

        # Right/mid stacked stroke-echo shaped cutout — driven by modules/layouts.json safe zones!
        hz = self.layout.get("hero_zone", {"cx": 0.72, "cy": 0.46, "w": 0.34, "h": 0.56})
        shape = sc.get("shape", "arch")
        hw = int(self.w * (float(hz["w"]) if not self.is_vertical else float(hz["w"]) * 0.90))
        hh = int(self.h * (float(hz["h"]) if not self.is_vertical else float(hz["h"]) * 0.92))
        if shape in ("circle", "hex", "diamond", "octagon"):
            side = min(hw, hh)
            hw, hh = side, side
        stroke_col = resolve_accent(sc.get("stroke", "white")) if sc.get("stroke") else PALETTE["white"]
        rim = max(5, int(9 * self.s))
        card = self._cached(("echo_sh", sc.get("image"), hw, hh, shape, stroke_col),
                            lambda: shaped_clipping(
                                self.assets.fit(sc.get("image"), hw, hh, "cover", accent),
                                shape=shape, rim_px=rim, rim_color=stroke_col, shadow=True, seed=13))

        def _build_echo(alpha_scale: float):
            ec = shaped_clipping(
                ImageOps.grayscale(self.assets.fit(sc.get("image"), hw, hh, "cover", accent)).convert("RGBA"),
                shape=shape, rim_px=rim, rim_color=(245, 245, 245), shadow=False, seed=13,
            )
            ec.putalpha(ec.split()[-1].point(lambda a, s=alpha_scale: int(a * s)))
            return ec

        echo_near = self._cached(("echo_sh_1", sc.get("image"), hw, hh, shape), lambda: _build_echo(0.55))
        echo_far = self._cached(("echo_sh_2", sc.get("image"), hw, hh, shape), lambda: _build_echo(0.32))

        # Anchor inside layout hero_zone (survives 9:16 right rail + bottom CTA + IG 3:4 grid crop!)
        anchor_x = int(self.w * float(hz["cx"]) - card.width / 2)
        anchor_y = int(self.h * float(hz["cy"]) - card.height / 2)
        slide = ease_out_expo(min(1.0, t / 0.65))
        drift = int(p * 14 * self.s)
        for k in range(3, 0, -1):
            ox = anchor_x - int(k * 36 * self.s * slide) - drift // (k + 1)
            oy = anchor_y + int(k * 8 * self.s * slide)
            img.alpha_composite(echo_near if k == 1 else echo_far, (ox, oy))
        img.alpha_composite(card, (anchor_x - drift, anchor_y))

        # Red/accent target lock-on marquee on foreground cutout
        if t > 0.25 and shape in ("rect", "arch", "wafer", "torn"):
            lp = ease_out_cubic((t - 0.25) / 0.35)
            pad_c = (card.width - hw) // 2
            bx1 = anchor_x - drift + pad_c + int(hw * 0.20)
            by1 = anchor_y + pad_c + int(hh * 0.18)
            bx2 = bx1 + int(hw * 0.60 * lp)
            by2 = by1 + int(hh * 0.52 * lp)
            draw_marquee_box(d, (bx1, by1, bx2, by2), color=PALETTE["red"], width=max(2, int(3 * self.s)),
                             handle=int(5 * self.s), corner_tag=PALETTE["red"])

        # Display title drawn LAST (ALWAYS 100% visible on top, anchored via modules/layouts.json!)
        tz = self.layout.get("title_zone", {"x": 0.075, "y": 0.24, "w": 0.42})
        title = sc.get("title", "DEMO")
        sub = sc.get("subtitle", "")
        f_big = get_font("display", int(126 * self.s * (1.45 if (self.is_vertical and self.wiggle_amp > 0) else 1.0)))
        f_sub = get_font("mono", int(26 * self.s * (1.15 if self.is_vertical else 1.0)))
        left_x = int(self.w * float(tz["x"]))
        lines = wrap_text(d, title, f_big, int(self.w * float(tz["w"])))
        ty = int(self.h * float(tz["y"]))
        line_h = int((126 if not self.is_vertical else 108) * self.s * (1.35 if (self.is_vertical and self.wiggle_amp > 0) else 1.0))
        draw_masked_lines(img, lines, left_x, ty, line_h, f_big, PALETTE["white"],
                          t=t, start=0.04, stagger=0.08, dur=0.48, max_lines=3)
        if sub:
            sp = ease_out_expo(clamp((t - 0.22) / 0.42))
            if sp > 0.02:
                sy = ty + len(lines[:3]) * line_h + int(24 * self.s)
                sub_off = int((1.0 - sp) * 24 * self.s)
                d.rectangle([left_x, sy + int(4 * self.s) + sub_off, left_x + int(34 * self.s), sy + int(26 * self.s) + sub_off], fill=accent)
                d.text((left_x + int(48 * self.s), sy - int(2 * self.s) + sub_off), sub.upper(),
                       font=pick_font_for_text(f_sub, sub), fill=PALETTE["muted"])
        return self._finish(img, add_vig=True)

    # --- Scene 2: halftone_dossier (V1 0:10, V2 0:13.5) — full header visible + shaped cutout ---
    def scene_halftone_dossier(self, sc, t, p, dur, accent):
        img = Image.new("RGBA", (self.w, self.h), (*PALETTE["dark"], 255))
        d = ImageDraw.Draw(img)

        # Halftone shaped cutout positioned cleanly BELOW top headline band (zero buried letters!)
        shape = sc.get("shape", "hex")
        pw = int(self.w * (0.40 if not self.is_vertical else 0.72))
        ph = int(self.h * (0.50 if not self.is_vertical else 0.36))
        if shape in ("circle", "hex", "diamond", "octagon"):
            side = min(pw, ph)
            pw, ph = side, side
        ht = self._cached(("ht", sc.get("image"), pw, ph),
                          lambda: halftone_bw(self.assets.fit(sc.get("image"), pw, ph, "cover", accent),
                                              dot=max(5, int(7 * self.s))))
        ht_cut = self._cached(("ht_sh", sc.get("image"), pw, ph, shape),
                              lambda: shaped_clipping(ht, shape=shape, rim_px=max(5, int(8 * self.s)),
                                                      rim_color=PALETTE["paper_hi"], shadow=True, seed=23))
        z = 1.0 + 0.04 * p
        tw, th = ht_cut.size
        zw, zh = int(tw * z), int(th * z)
        ht_z = ht_cut.resize((zw, zh), Image.Resampling.BILINEAR)
        anchor_cx = int(self.w * (0.71 if not self.is_vertical else 0.50))
        anchor_cy = int(self.h * (0.53 if not self.is_vertical else 0.60))
        img.alpha_composite(ht_z, (anchor_cx - zw // 2, anchor_cy - zh // 2))

        # Crisp dossier body lines in left column with generous breathing room
        body = sc.get("subtitle") or "Internal engineering breakdown — key architecture, constraints, and real-world evidence."
        f_body = get_font("body", int(33 * self.s))
        lines = wrap_text(d, body, f_body, int(self.w * 0.42))
        draw_masked_lines(img, lines, int(self.w * 0.072), int(self.h * 0.35), int(48 * self.s),
                          f_body, (236, 238, 242), t=t, start=0.14, stagger=0.065, dur=0.40, max_lines=6)

        # Full gothic headline drawn LAST across dedicated top band (auto-fit width, 100% readable!)
        hdr = (sc.get("title") or "CLASSIFIED").upper()[:18]
        hdr_px = int(124 * self.s)
        f_hdr = get_font("gothic", hdr_px)
        max_hw = int(self.w * 0.85)
        tw_h = d.textlength(hdr, font=f_hdr)
        if tw_h > max_hw and tw_h > 0:
            f_hdr = get_font("gothic", max(42, int(hdr_px * max_hw / tw_h)))
        hp = ease_out_expo(clamp(t / 0.50))
        hx = int(self.w * 0.072 + (1.0 - hp) * -32 * self.s)
        d.text((hx, int(self.h * 0.075)), hdr, font=pick_font_for_text(f_hdr, hdr), fill=accent)
        # Subtle divider rule separating headline zone from cutout zone
        d.line([(int(self.w * 0.072), int(self.h * 0.255)), (int(self.w * 0.928), int(self.h * 0.255))],
               fill=(*accent[:3], 140), width=2)
        return self._finish(img, add_vig=True)

    # --- Scene 3: article_highlight (V1 0:16, 1:02, V2 0:02.3) ---
    def scene_article_highlight(self, sc, t, p, dur, accent):
        img = self.paper_grid.copy()
        d = ImageDraw.Draw(img)
        headline = sc.get("title") or "How One Small Change Unlocked 10x Faster Results"
        highlight_words = (sc.get("highlight") or headline.split()[0:3])
        if isinstance(highlight_words, str):
            highlight_words = highlight_words.split()
        hl_set = {w.lower().strip(".,?!:\u0964\u0965") for w in highlight_words}
        source = sc.get("source") or "PROJECT REPORT • LIVE DEMO"
        meta = sc.get("subtitle") or "Key finding verified from real production screenshots"

        # Animate gentle zoom-in
        margin_x = int(self.w * 0.12)
        top_y = int(self.h * 0.13)
        f_src = pick_font_for_text(get_font("mono", int(24 * self.s)), source)
        f_hl = pick_font_for_text(get_font("display", int(62 * self.s)), headline)
        f_meta = pick_font_for_text(get_font("regular", int(26 * self.s)), meta)

        d.text((margin_x, top_y), source.upper(), font=f_src, fill=(90, 95, 105))
        d.line([(margin_x, top_y + int(36 * self.s)), (self.w - margin_x, top_y + int(36 * self.s))],
               fill=(195, 192, 184), width=2)

        # Draw headline with staggered marker-sweep highlight (organic rounded marker!)
        sweep = ease_out_cubic(min(1.0, max(0.0, (t - 0.24) / 0.85)))
        lines = wrap_text(d, headline, f_hl, self.w - margin_x * 2)
        hy = top_y + int(54 * self.s)
        hl_col = resolve_accent(sc.get("accent") or "amber")
        for li, ln in enumerate(lines[:3]):
            lp = ease_out_expo(clamp((t - 0.04 - li * 0.07) / 0.38))
            y_off = int((1.0 - lp) * 18 * self.s)
            cx = margin_x
            for wd in ln.split():
                ww = d.textlength(wd, font=f_hl)
                adv = d.textlength(wd + " ", font=f_hl)
                if wd.lower().strip(".,?!:\u0964\u0965") in hl_set:
                    bar_w = int(ww * sweep)
                    if bar_w > 4:
                        d.rounded_rectangle([cx - int(5 * self.s), hy + int(8 * self.s) + y_off,
                                             cx + bar_w + int(5 * self.s), hy + int(68 * self.s) + y_off],
                                            radius=int(7 * self.s), fill=hl_col)
                d.text((cx, hy + y_off), wd, font=f_hl, fill=PALETTE["ink"])
                cx += adv
            hy += int(74 * self.s)
        d.text((margin_x, hy + int(10 * self.s)), meta, font=f_meta, fill=(90, 95, 105))

        # Hero photo/clip mounted cleanly ABOVE caption safe zone!
        img_y = hy + int(68 * self.s)
        img_w = self.w - margin_x * 2
        img_h = max(int(180 * self.s), int(self.h * 0.77) - img_y)
        media_name = sc.get("clip") or sc.get("image")
        hero = self.assets.fit_at(media_name, img_w, img_h, t, "cover", hl_col,
                                  clip_start=sc.get("clip_start", 0.0),
                                  clip_end=sc.get("clip_end")).convert("RGB")
        # Gentle push-in inside the clipping
        z = 1.0 + 0.07 * p
        zh_im = hero.resize((int(img_w * z), int(img_h * z)), Image.Resampling.BILINEAR)
        crop_x = int((zh_im.width - img_w) / 2)
        crop_y = int((zh_im.height - img_h) / 2)
        cropped = zh_im.crop((crop_x, crop_y, crop_x + img_w, crop_y + img_h))
        if self.assets.is_video(media_name):
            img.paste(cropped, (margin_x, img_y))
            d = ImageDraw.Draw(img)
            d.rectangle([margin_x, img_y, margin_x + img_w, img_y + img_h], outline=PALETTE["ink"], width=3)
        else:
            clip_shape = sc.get("shape", "torn")
            rim_m = self._cached(
                ("ah_shape_mask", clip_shape, img_w, img_h),
                lambda: shaped_clipping(Image.new("RGB", (img_w, img_h), (255, 255, 255)),
                                        shape=clip_shape, rim_px=max(4, int(6 * self.s)),
                                        rim_color=PALETTE["paper_hi"], shadow=True, seed=31),
            )
            inner_m = self._cached(
                ("ah_inner_mask", clip_shape, img_w, img_h),
                lambda: _draw_shape_mask(img_w, img_h, img_w, img_h, 0, clip_shape, expand=-0.5, seed=31),
            )
            pad = (rim_m.width - img_w) // 2
            rgba = img.convert("RGBA")
            rgba.alpha_composite(rim_m, (margin_x - pad, img_y - pad))
            rgba.paste(cropped, (margin_x, img_y), inner_m)
            img = rgba.convert("RGB")
            d = ImageDraw.Draw(img)

        # Animated target reticle locking onto hero center
        rp = ease_out_cubic(min(1.0, max(0.0, (t - 0.45) / 0.5)))
        if rp > 0.05:
            rcx = margin_x + int(img_w * sc.get("focus_x", 0.5))
            rcy = img_y + int(img_h * sc.get("focus_y", 0.5))
            rr = int((130 - 52 * rp) * self.s)
            d.ellipse([rcx - rr, rcy - rr, rcx + rr, rcy + rr], outline=(255, 255, 255), width=max(2, int(4 * self.s)))
            d.line([(rcx - rr - 14, rcy), (rcx - rr + 12, rcy)], fill=hl_col, width=3)
            d.line([(rcx + rr - 12, rcy), (rcx + rr + 14, rcy)], fill=hl_col, width=3)
            d.line([(rcx, rcy - rr - 14), (rcx, rcy - rr + 12)], fill=hl_col, width=3)
            d.line([(rcx, rcy + rr - 12), (rcx, rcy + rr + 14)], fill=hl_col, width=3)

        return self._finish(img, add_vig=False, grain=True)

    # --- Scene 4: marquee_focus (V1 0:14, 0:31, 0:42) — supports live MP4/WebM clips! ---
    def scene_marquee_focus(self, sc, t, p, dur, accent):
        img_name = sc.get("clip") or sc.get("image")
        bg = self._cached(
            ("mf_bg", img_name, self.w, self.h),
            lambda: Image.eval(
                self.assets.fit(img_name, self.w, self.h, "cover", accent).convert("RGB").filter(ImageFilter.GaussianBlur(14)),
                lambda v: int(v * 0.28),
            ),
        ).copy()
        d = ImageDraw.Draw(bg)

        # Crisp centered focus window framed by animated marquee handles
        fw = int(self.w * (0.68 if not self.is_vertical else 0.86))
        fh = int(self.h * (0.62 if not self.is_vertical else 0.46))
        fy = int(self.h * (0.15 if not self.is_vertical else 0.22))
        open_p = ease_out_expo(min(1.0, t / 0.45))
        cfw, cfh = max(40, int(fw * (0.6 + 0.4 * open_p))), max(40, int(fh * (0.6 + 0.4 * open_p)))
        cfx, cfy = (self.w - cfw) // 2, fy + (fh - cfh) // 2

        if self.assets.is_video(img_name):
            card = self.assets.fit_at(img_name, fw, fh, t, "cover", accent,
                                      clip_start=sc.get("clip_start", 0.0),
                                      clip_end=sc.get("clip_end")).convert("RGB")
        else:
            card = self._cached(("mf_card", img_name, fw, fh),
                                lambda: self.assets.fit(img_name, fw, fh, "cover", accent).convert("RGB"))
        z = 1.0 + 0.05 * p
        zc = card.resize((int(fw * z), int(fh * z)), Image.Resampling.BILINEAR)
        bg.paste(zc.crop(((zc.width - cfw) // 2, (zc.height - cfh) // 2,
                          (zc.width + cfw) // 2, (zc.height + cfh) // 2)), (cfx, cfy))
        d = ImageDraw.Draw(bg)
        draw_marquee_box(d, (cfx, cfy, cfx + cfw, cfy + cfh), color=PALETTE["white"],
                         width=max(2, int(3 * self.s)), handle=int(7 * self.s), corner_tag=accent)

        # Floating stat/label pill top-right
        badge = sc.get("badge") or sc.get("title")
        if badge:
            f_b = pick_font_for_text(get_font("mono", int(28 * self.s)), badge)
            bw = int(d.textlength(badge.upper(), font=f_b) + 34 * self.s)
            bx, by = cfx + cfw - bw - int(18 * self.s), cfy + int(18 * self.s)
            d.rectangle([bx, by, bx + bw, by + int(48 * self.s)], fill=accent)
            lum = 0.299 * accent[0] + 0.587 * accent[1] + 0.114 * accent[2]
            tc = PALETTE["ink"] if lum > 140 else PALETTE["white"]
            d.text((bx + int(17 * self.s), by + int(9 * self.s)), badge.upper(), font=f_b, fill=tc)
        if sc.get("subtitle"):
            f_s = get_font("body", int(30 * self.s))
            draw_text_centered(d, self.w // 2, cfy + cfh + int(34 * self.s),
                               sc["subtitle"], f_s, PALETTE["white"])
        return self._finish(bg, add_vig=True)

    # --- Scene 5: stat_slam (V1 0:58, V2 0:07.3) ---
    def scene_stat_slam(self, sc, t, p, dur, accent):
        img = Image.new("RGB", (self.w, self.h), accent)
        # Subtle darker diagonal sheen strip for depth (like V1 0:58)
        ov = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        sheen_x = int(-self.w * 0.3 + self.w * 1.4 * p)
        od.polygon([(sheen_x, 0), (sheen_x + int(280 * self.s), 0),
                    (sheen_x + int(80 * self.s), self.h), (sheen_x - int(200 * self.s), self.h)],
                   fill=(255, 255, 255, 34))
        img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
        d = ImageDraw.Draw(img)

        lum = 0.299 * accent[0] + 0.587 * accent[1] + 0.114 * accent[2]
        fg = PALETTE["ink"] if lum > 175 else PALETTE["white"]
        val = str(sc.get("value") or sc.get("title") or "10x")
        unit = sc.get("unit") or sc.get("subtitle") or ""
        kicker = sc.get("kicker") or ""

        spring_p = ease_spring(clamp(t / 0.58), damping=0.72, freq=10.5)
        f_num = pick_font_for_text(get_font("impact", int(390 * self.s if len(val) <= 4 else 250 * self.s)), val)
        f_unit = pick_font_for_text(get_font("display", int(68 * self.s)), unit)
        f_kick = pick_font_for_text(get_font("mono", int(30 * self.s)), kicker)

        nx = int(self.w * (0.38 if not self.is_vertical else 0.5) + (1 - spring_p) * 210 * self.s)
        draw_text_centered(d, nx, int(self.h * (0.47 if not self.is_vertical else 0.34)), val, f_num, fg)
        if kicker:
            d.text((int(self.w * 0.08), int(self.h * 0.11)), kicker.upper(), font=f_kick, fill=fg)
        if unit:
            up = ease_out_expo(clamp((t - 0.16) / 0.42))
            ux = int(self.w * (0.76 if not self.is_vertical else 0.5))
            uy = int(self.h * (0.48 if not self.is_vertical else 0.47) + (1.0 - up) * 24 * self.s)
            for idx, ln in enumerate(wrap_text(d, unit, f_unit, int(self.w * 0.34))[:3]):
                draw_text_centered(d, ux, uy + idx * int(76 * self.s), ln, f_unit, fg)
        return self._finish(img, add_vig=False, grain=True)

    # --- Scene 6: diagram_flow (V1 0:22 + Veritasium drafting-grid progressive build) ---
    def scene_diagram_flow(self, sc, t, p, dur, accent):
        theme = sc.get("theme", "paper")
        is_dark = theme in ("dark", "blueprint")
        img = (self.dark_grid if is_dark else self.paper_grid).copy()
        d = ImageDraw.Draw(img)
        fg = PALETTE["white"] if is_dark else PALETTE["ink"]
        sub_fg = PALETTE["muted"] if is_dark else (86, 92, 102)
        card_bg = (20, 26, 36) if is_dark else (255, 255, 255)

        title = sc.get("title") or "HOW IT WORKS"
        f_t = pick_font_for_text(get_font("mono", int(28 * self.s)), title)
        d.text((int(76 * self.s), int(56 * self.s)), f"// {title.upper()}", font=f_t, fill=accent if is_dark else fg)

        nodes = sc.get("nodes") or [
            {"label": "Input"}, {"label": "Process"}, {"label": "Output"}
        ]
        n = min(5, max(2, len(nodes)))
        nodes = nodes[:n]
        margin_x = int(self.w * 0.07)
        span_w = self.w - margin_x * 2
        slot_w = span_w // n
        box_w = min(int(430 * self.s), int(slot_w * 0.82))
        box_h = int(340 * self.s)
        cy = int(self.h * 0.45)
        cy_arrow = cy - int(22 * self.s)

        f_lbl = get_font("body", int(36 * self.s))
        f_sub = get_font("regular", int(24 * self.s))

        # Stagger progressive reveals with editorial cutout shapes (circle, hex, wafer, arch, diamond — exact V1 0:22 nod!)
        default_shapes = ["circle", "hex", "wafer", "arch", "diamond"]
        step_dur = max(0.35, (dur * 0.68) / n)
        rgba = img.convert("RGBA")
        # Pass 1: draw connector arrows FIRST so they tuck cleanly behind every shaped cutout!
        centers = [(margin_x + slot_w * i + slot_w // 2, cy) for i in range(n)]
        node_specs = []
        for i, nd in enumerate(nodes):
            nd_shape = nd.get("shape") or sc.get("shape") or default_shapes[i % len(default_shapes)]
            side = int(min(box_w, box_h) * 0.90)
            nw = side if nd_shape in ("circle", "hex", "diamond", "octagon") else int(box_w * 0.86)
            nh = side if nd_shape in ("circle", "hex", "diamond", "octagon") else int(box_h * 0.82)
            node_specs.append((nd_shape, nw, nh))
            if i > 0:
                appear = ease_out_back(min(1.0, max(0.0, (t - i * step_dur) / 0.40)), 1.3)
                if appear > 0.02:
                    ap = ease_out_cubic(min(1.0, max(0.0, (t - i * step_dur + 0.18) / 0.30)))
                    px = centers[i - 1][0]
                    ex = centers[i][0] - nw // 2 - int(14 * self.s)
                    cur_ex = int(px + (ex - px) * ap)
                    line_col = accent if i == n - 1 else fg
                    dr = ImageDraw.Draw(rgba)
                    dr.line([(px, cy_arrow), (cur_ex, cy_arrow)], fill=line_col, width=max(3, int(4 * self.s)))
                    if ap > 0.85:
                        ah = int(12 * self.s)
                        dr.polygon([(cur_ex, cy_arrow), (cur_ex - ah, cy_arrow - ah // 2 - 2), (cur_ex - ah, cy_arrow + ah // 2 + 2)],
                                   fill=line_col)

        # Pass 2: draw shaped cutout nodes cleanly ON TOP of the arrows!
        for i, nd in enumerate(nodes):
            cx, _ = centers[i]
            appear = ease_out_back(min(1.0, max(0.0, (t - i * step_dur) / 0.40)), 1.3)
            if appear <= 0.02:
                continue
            nd_shape, nw, nh = node_specs[i]
            scale_a = 0.72 + 0.28 * min(1.0, appear)
            border = accent if i == n - 1 else fg
            img_name = nd.get("image")
            if img_name:
                cut = self._cached(
                    ("df_node", img_name, nw, nh, nd_shape, border),
                    lambda n_=img_name, w_=nw, h_=nh, sh_=nd_shape, b_=border: shaped_clipping(
                        self.assets.fit(n_, w_, h_, "cover", accent),
                        shape=sh_, rim_px=max(4, int(6 * self.s)), rim_color=b_, shadow=True, seed=40 + i,
                    ),
                )
            else:
                def _build_badge(idx_=i, lbl_=nd.get("label", f"Step {i+1}"), w_=nw, h_=nh, sh_=nd_shape, b_=border):
                    base = Image.new("RGBA", (w_, h_), (*card_bg, 255))
                    bd = ImageDraw.Draw(base)
                    f_idx = get_font("mono", int(58 * self.s))
                    draw_text_centered(bd, w_ // 2, h_ // 2 - int(18 * self.s), f"0{idx_+1}", f_idx, accent)
                    if nd.get("sub"):
                        draw_text_centered(bd, w_ // 2, h_ // 2 + int(42 * self.s), nd["sub"][:20], f_sub, sub_fg)
                    return shaped_clipping(base, shape=sh_, rim_px=max(4, int(6 * self.s)), rim_color=b_, shadow=True, seed=40 + idx_)
                cut = self._cached(("df_badge", i, nd.get("label"), nw, nh, nd_shape, border, is_dark), _build_badge)

            cw_s, ch_s = max(8, int(cut.width * scale_a)), max(8, int(cut.height * scale_a))
            cut_s = cut.resize((cw_s, ch_s), Image.Resampling.BILINEAR)
            rgba.alpha_composite(cut_s, (cx - cw_s // 2, cy - ch_s // 2 - int(22 * self.s)))

            # Crisp label cleanly BELOW the shaped node (never obscured!)
            dr = ImageDraw.Draw(rgba)
            draw_text_centered(dr, cx, cy + nh // 2 + int(16 * self.s), nd.get("label", f"Step {i+1}"), f_lbl, fg)
            if img_name and nd.get("sub"):
                draw_text_centered(dr, cx, cy + nh // 2 + int(52 * self.s), nd["sub"][:24], f_sub, sub_fg)

        img = rgba.convert("RGB")
        d = ImageDraw.Draw(img)

        if sc.get("subtitle"):
            draw_text_centered(d, self.w // 2, int(self.h * 0.765), sc["subtitle"],
                               get_font("body", int(30 * self.s)), sub_fg)
        return self._finish(img, add_vig=is_dark, grain=True)

    # --- Scene 7: diagram_rays (Veritasium A_5xGnBny0k physics/geometry schematic!) ---
    def scene_diagram_rays(self, sc, t, p, dur, accent):
        img = self.dark_grid.copy()
        d = ImageDraw.Draw(img)
        f_hdr = get_font("mono", int(32 * self.s))
        f_lbl = get_font("display", int(46 * self.s))
        f_sm = get_font("mono", int(28 * self.s))

        title = sc.get("title") or "WHY GEOMETRY BEATS COATING"
        f_hdr = pick_font_for_text(f_hdr, title)
        left_lbl = sc.get("left_label") or "CONVENTIONAL"
        right_lbl = sc.get("right_label") or "DEFLECTED"
        left_metric = sc.get("left_metric") or "ECHO: HIGH"
        right_metric = sc.get("right_metric") or "ECHO: ~0%"

        d.text((int(76 * self.s), int(54 * self.s)), f"// {title.upper()}", font=f_hdr, fill=accent)

        # Two clean blueprint panels side-by-side
        mid_x = self.w // 2
        d.line([(mid_x, int(120 * self.s)), (mid_x, int(self.h * 0.78))], fill=(48, 64, 84), width=2)

        def draw_panel(cx: int, cy: int, lbl: str, metric: str, smart: bool):
            col = accent if smart else PALETTE["red"]
            draw_text_centered(d, cx, int(self.h * 0.17), lbl.upper(), f_lbl, PALETTE["white"])
            # Emitter/detector node on left
            ex, ey = cx - int(290 * self.s), cy
            d.ellipse([ex - int(16 * self.s), ey - int(16 * self.s), ex + int(16 * self.s), ey + int(16 * self.s)],
                      outline=PALETTE["cyan"], width=3)
            d.text((ex - int(44 * self.s), ey + int(28 * self.s)), "SIGNAL", font=f_sm, fill=PALETTE["cyan"])

            # Target shape on right
            tx, ty = cx + int(130 * self.s), cy
            if not smart:
                # Curved cylinder/dish -> bounces rays BACK to source
                r = int(95 * self.s)
                d.ellipse([tx - r, ty - r, tx + r, ty + r], fill=(22, 30, 44), outline=(220, 226, 236), width=3)
            else:
                # Angled faceted stealth wedge -> deflects rays AWAY from detector
                pts = [(tx - int(85 * self.s), ty), (tx + int(95 * self.s), ty - int(120 * self.s)),
                       (tx + int(120 * self.s), ty + int(20 * self.s)), (tx + int(45 * self.s), ty + int(115 * self.s))]
                d.polygon(pts, fill=(22, 30, 44), outline=accent)
                d.line(pts + [pts[0]], fill=accent, width=3)

            # Animated incident + reflected rays
            ray_p = clamp((t - (0.2 if not smart else dur * 0.35)) / 1.4)
            for k in (-1, 0, 1):
                ry = ey + k * int(26 * self.s)
                hit_x = tx - (int(90 * self.s) if not smart else int(30 * self.s - k * 34 * self.s))
                hit_y = ry
                inc_p = clamp(ray_p * 2.0)
                cur_x = int(ex + int(20 * self.s) + (hit_x - (ex + int(20 * self.s))) * inc_p)
                if inc_p > 0.02:
                    d.line([(ex + int(20 * self.s), ry), (cur_x, ry)], fill=PALETTE["cyan"], width=3)
                if ray_p > 0.5:
                    ref_p = clamp((ray_p - 0.5) * 2.0)
                    if not smart:
                        # Return right back to detector!
                        end_x = int(hit_x + (ex + int(20 * self.s) - hit_x) * ref_p)
                        end_y = int(hit_y + (ey - hit_y) * ref_p * 0.7)
                    else:
                        # Deflect sharply upward/away away from detector!
                        ang = -1.15 + k * 0.12 if k <= 0 else 1.15 + k * 0.10
                        L = int(280 * self.s * ref_p)
                        end_x = int(hit_x + math.cos(ang) * L)
                        end_y = int(hit_y + math.sin(ang) * L)
                    d.line([(hit_x, hit_y), (end_x, end_y)], fill=col, width=3)

            # Detector flash ring when echoed back
            if not smart and ray_p >= 0.92:
                pulse_r = int((26 + (t * 30 % 22)) * self.s)
                d.ellipse([ex - pulse_r, ey - pulse_r, ex + pulse_r, ey + pulse_r], outline=PALETTE["red"], width=2)

            # Readout badge
            by = int(self.h * 0.70)
            bw = int(380 * self.s)
            d.rounded_rectangle([cx - bw // 2, by, cx + bw // 2, by + int(62 * self.s)],
                                radius=int(10 * self.s), fill=(18, 24, 34), outline=col, width=3)
            draw_text_centered(d, cx, by + int(31 * self.s), metric.upper(), f_sm, col)

        draw_panel(self.w // 4, int(self.h * 0.45), left_lbl, left_metric, False)
        draw_panel(3 * self.w // 4, int(self.h * 0.45), right_lbl, right_metric, True)
        return self._finish(img, add_vig=True)

    # --- Scene 8: compare_cards (V2 0:46–0:50 escalation stack!) ---
    def scene_compare_cards(self, sc, t, p, dur, accent):
        img = Image.new("RGB", (self.w, self.h), PALETTE["dark"])
        d = ImageDraw.Draw(img)
        cards = (sc.get("cards") or [
            {"value": "2 FPS", "label": "Before"},
            {"value": "40 FPS", "label": "After"},
            {"value": "30 FPS", "label": "Baseline"},
        ])[:3]
        k = len(cards)
        # How many cards have entered so far
        step = dur * 0.72 / k
        visible = [i for i in range(k) if t >= i * step * 0.85]
        if not visible:
            visible = [0]
        gap = int(28 * self.s)
        pad_x = int(self.w * 0.07)
        area_w = self.w - pad_x * 2
        card_w = (area_w - gap * (k - 1)) // k
        card_h = int(self.h * 0.54)
        top_y = int(self.h * 0.15)

        f_val = get_font("impact", int(124 * self.s if k == 3 else 150 * self.s))
        f_lbl = get_font("mono", int(26 * self.s))

        active_slot = visible[-1]
        for i in visible:
            c = cards[i]
            enter_t = i * step * 0.85
            ep = ease_out_expo(min(1.0, (t - enter_t) / 0.42))
            x = pad_x + i * (card_w + gap) + int((1 - ep) * 140 * self.s)
            img_name = c.get("clip") or c.get("image")
            if self.assets.is_video(img_name):
                raw_vid = self.assets.fit_at(img_name, card_w, card_h, max(0.0, t - enter_t), "cover", accent,
                                             clip_start=c.get("clip_start", 0.0),
                                             clip_end=c.get("clip_end")).convert("RGB")
                if i != active_slot:
                    photo = Image.eval(ImageOps.grayscale(raw_vid).convert("RGB"), lambda v: int(v * 0.36))
                else:
                    photo = Image.eval(raw_vid, lambda v: int(v * 0.56))
            elif i != active_slot:
                photo = self._cached(
                    ("cmp_dim", img_name, card_w, card_h),
                    lambda n=img_name: Image.eval(
                        ImageOps.grayscale(self.assets.fit(n, card_w, card_h, "cover", accent)).convert("RGB"),
                        lambda v: int(v * 0.36),
                    ),
                )
            else:
                photo = self._cached(
                    ("cmp_act", img_name, card_w, card_h),
                    lambda n=img_name: Image.eval(
                        self.assets.fit(n, card_w, card_h, "cover", accent).convert("RGB"),
                        lambda v: int(v * 0.56),
                    ),
                )
            img.paste(photo, (x, top_y))
            d = ImageDraw.Draw(img)
            border = accent if i == active_slot else (60, 66, 76)
            d.rectangle([x, top_y, x + card_w, top_y + card_h], outline=border, width=max(2, int(4 * self.s)))
            # Giant stat centered over card
            draw_text_centered(d, x + card_w // 2, top_y + int(card_h * 0.48),
                               str(c.get("value", "")), f_val,
                               PALETTE["white"] if i == active_slot else (175, 180, 188))
            draw_text_centered(d, x + card_w // 2, top_y + int(card_h * 0.66),
                               str(c.get("label", "")).upper(), f_lbl,
                               accent if i == active_slot else (140, 146, 156))
        return self._finish(img, add_vig=True)

    # --- Scene 9: tile_slam (V2 0:10.5 collage wall + elastic vertical-stretch word!) ---
    def scene_tile_slam(self, sc, t, p, dur, accent):
        img = Image.new("RGBA", (self.w, self.h), (*PALETTE["dark"], 255))
        pool = sc.get("images") or self.assets.list_available()[:8] or [sc.get("image")]
        cols, rows = 4, 3
        spread = ease_out_expo(min(1.0, t / 0.7))
        tw, th = int(self.w * 0.21), int(self.h * 0.24)
        def _tile_dim(n):
            tile = self.assets.fit(n, tw, th, "cover", accent)
            rgb = Image.eval(tile.convert("RGB"), lambda v: int(v * 0.62))
            return Image.merge("RGBA", (*rgb.split(), tile.split()[-1]))

        for r in range(rows):
            for c in range(cols):
                name = pool[(r * cols + c) % max(1, len(pool))]
                dim = self._cached(("tile_dim", name, tw, th), lambda n=name: _tile_dim(n))
                bx = self.w * (0.14 + c * 0.24)
                by = self.h * (0.18 + r * 0.30)
                # Expand outward from center as word slams in
                ox = (bx - self.w / 2) * (0.72 + 0.36 * spread) + self.w / 2 - tw / 2
                oy = (by - self.h / 2) * (0.72 + 0.36 * spread) + self.h / 2 - th / 2
                img.alpha_composite(dim, (int(ox), int(oy)))

        # Giant vertically stretched display word snapping down to 1.0x!
        word = (sc.get("title") or "INSTANTLY").upper()
        f_w = get_font("display", int(190 * self.s))
        layer = Image.new("RGBA", (self.w, int(self.h * 0.55)), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        draw_text_centered(ld, self.w // 2, layer.height // 2, word, f_w, PALETTE["white"])
        elastic = ease_out_back(min(1.0, t / 0.45), 1.6)
        sy = max(1.0, 2.5 - 1.5 * elastic)
        sx = min(1.0, 0.72 + 0.28 * elastic)
        lw = max(10, int(layer.width * sx))
        lh = max(10, int(layer.height * sy))
        stretched = layer.resize((lw, lh), Image.Resampling.BILINEAR)
        img.alpha_composite(stretched, ((self.w - lw) // 2, (self.h - lh) // 2))
        return self._finish(img, add_vig=True)

    # --- Scene 10: scramble_text (V1 0:32, V2 0:37.5 cipher decode!) ---
    def scene_scramble_text(self, sc, t, p, dur, accent):
        img = Image.new("RGB", (self.w, self.h), PALETTE["dark"])
        d = ImageDraw.Draw(img)
        target = sc.get("title") or sc.get("narration") or "THE REAL SECRET"
        target = target[:46]
        charset = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#$%&*"
        decode_p = clamp((t - 0.1) / max(0.6, dur * 0.6))
        settled = int(len(target) * decode_p)
        rng = random.Random(int(t * 20))
        shown = []
        for idx, ch in enumerate(target):
            if ch == " ":
                shown.append(" ")
            elif idx < settled:
                shown.append(ch)
            else:
                shown.append(rng.choice(charset))
        out_str = "".join(shown)
        f = pick_font_for_text(get_font("mono", int(58 * self.s if len(target) <= 28 else 42 * self.s)), out_str)
        tw = d.textlength(out_str, font=f)
        tx, ty = int((self.w - tw) / 2), int(self.h * 0.46)
        d.text((tx, ty), out_str, font=f, fill=PALETTE["white"])
        # Glowing amber cursor block
        if int(t * 8) % 2 == 0 or decode_p < 1.0:
            d.rectangle([tx + tw + int(10 * self.s), ty + int(4 * self.s),
                         tx + tw + int(34 * self.s), ty + int(56 * self.s)], fill=accent)
        return self._finish(img, add_vig=True)

    # --- Scene 11: media_showcase (V1 0:06, V2 0:16.5, 0:40 + Ken Burns + live MP4 clips!) ---
    def scene_media_showcase(self, sc, t, p, dur, accent):
        media_name = sc.get("clip") or sc.get("image")
        base = self.assets.fit_at(media_name, self.w, self.h, t, "cover", accent,
                                  clip_start=sc.get("clip_start", 0.0),
                                  clip_end=sc.get("clip_end")).convert("RGB")
        z = 1.0 + 0.08 * ease_in_out_cubic(p)
        zw, zh = int(self.w * z), int(self.h * z)
        zoomed = base.resize((zw, zh), Image.Resampling.BILINEAR)
        crop = zoomed.crop(((zw - self.w) // 2, (zh - self.h) // 2,
                            (zw + self.w) // 2, (zh + self.h) // 2))
        if sc.get("desaturate"):
            crop = ImageOps.grayscale(crop).convert("RGB")
        d = ImageDraw.Draw(crop)
        if sc.get("title"):
            f = get_font("display", int(68 * self.s))
            draw_text_centered(d, self.w // 2, int(self.h * 0.16), sc["title"], f, PALETTE["white"])
        # Optional spatial pill words (V1 0:08)
        pills = sc.get("pills") or []
        if pills:
            f_p = get_font("body", int(30 * self.s))
            spots = [(0.20, 0.28), (0.76, 0.30), (0.26, 0.64), (0.72, 0.60)]
            for idx, word in enumerate(pills[:4]):
                if t >= idx * (dur * 0.18):
                    sx, sy = spots[idx]
                    f_pw = pick_font_for_text(f_p, word)
                    pw = d.textlength(word, font=f_pw)
                    px, py = int(self.w * sx - pw / 2), int(self.h * sy)
                    d.rounded_rectangle([px - int(14 * self.s), py - int(8 * self.s),
                                         px + pw + int(14 * self.s), py + int(42 * self.s)],
                                        radius=int(6 * self.s), fill=PALETTE["white"])
                    d.text((px, py), word, font=f_pw, fill=PALETTE["ink"])
        return self._finish(crop, add_vig=True)


# ---------------------------------------------------------------------------
# MP4-faithful Transition Compositors
# ---------------------------------------------------------------------------
def transition_frames_count(name: str, fps: int) -> int:
    mapping = {
        "cut": 0,
        "flash_white": max(4, int(fps * 0.16)),
        "split_invert": max(6, int(fps * 0.25)),
        "glitch_invert": max(6, int(fps * 0.25)),
        "stretch_cut": max(6, int(fps * 0.25)),
        "whip_left": max(8, int(fps * 0.33)),
        "whip_right": max(8, int(fps * 0.33)),
        "ink_splatter": max(11, int(fps * 0.42)),
        "torn_wipe": max(10, int(fps * 0.38)),
        "push_left": max(9, int(fps * 0.34)),
        "push_up": max(9, int(fps * 0.34)),
        "zoom_blur": max(9, int(fps * 0.34)),
        "fade": max(8, int(fps * 0.32)),
    }
    return mapping.get(name, max(6, int(fps * 0.25)))


def apply_transition(name: str, a: np.ndarray, b: np.ndarray, u: float) -> np.ndarray:
    """Blend frame `a` (outgoing) → `b` (incoming) at progress u ∈ [0, 1]."""
    h, w, _ = a.shape
    u = clamp(u)

    if name == "fade":
        e = ease_in_out_cubic(u)
        return np.clip(a.astype(np.float32) * (1.0 - e) + b.astype(np.float32) * e, 0, 255).astype(np.uint8)

    if name == "push_left" or name == "push_up":
        # Paired depth push: outgoing scales subtly down & dims while incoming glides in
        e = ease_out_expo(u)
        sc_a = 1.0 - 0.06 * e
        aw, ah = max(2, int(w * sc_a)), max(2, int(h * sc_a))
        a_dim = cv2.resize(a, (aw, ah), interpolation=cv2.INTER_LINEAR)
        a_bg = np.zeros_like(a)
        oy, ox = (h - ah) // 2, (w - aw) // 2
        a_bg[oy:oy + ah, ox:ox + aw] = (a_dim.astype(np.float32) * (1.0 - 0.45 * e)).astype(np.uint8)
        if name == "push_left":
            dx = int(w * (1.0 - e))
            out = a_bg.copy()
            if dx < w:
                out[:, dx:] = b[:, :w - dx]
            return out
        dy = int(h * (1.0 - e))
        out = a_bg.copy()
        if dy < h:
            out[dy:, :] = b[:h - dy, :]
        return out

    if name == "zoom_blur":
        # Smooth camera punch-through crossfade (ideal for Veritasium diagram beats!)
        e = ease_in_out_cubic(u)
        sa = 1.0 + 0.12 * e
        sb = 0.90 + 0.10 * e
        aw, ah = int(w * sa), int(h * sa)
        a_z = cv2.resize(a, (aw, ah), interpolation=cv2.INTER_LINEAR)[
            (ah - h) // 2:(ah - h) // 2 + h, (aw - w) // 2:(aw - w) // 2 + w
        ]
        bw, bh = int(w * sb), int(h * sb)
        b_pad = np.zeros_like(b)
        b_z = cv2.resize(b, (bw, bh), interpolation=cv2.INTER_LINEAR)
        oy, ox = (h - bh) // 2, (w - bw) // 2
        b_pad[oy:oy + bh, ox:ox + bw] = b_z
        k = int(1 + 11 * math.sin(math.pi * u))
        if k >= 3:
            k |= 1
            a_z = cv2.GaussianBlur(a_z, (k, k), 0)
            b_pad = cv2.GaussianBlur(b_pad, (k, k), 0)
        return np.clip(a_z.astype(np.float32) * (1.0 - e) + b_pad.astype(np.float32) * e, 0, 255).astype(np.uint8)

    if name == "torn_wipe":
        # Jagged ripped-paper sweep revealing next scene with fibrous off-white tear rim + shadow!
        e = ease_in_out_cubic(u)
        prof = _jagged_edge(h, max(18.0, w * 0.022), seed=77)
        edge_x = (w + 90) * e - 45 + prof[:, None]
        xx = np.arange(w, dtype=np.float32)[None, :]
        dist = xx - edge_x
        out = a.astype(np.float32)
        in_b = dist < -14
        rim = (dist >= -14) & (dist < 4)
        shad = (dist >= 4) & (dist < 30)
        out[np.broadcast_to(in_b, (h, w))] = b[np.broadcast_to(in_b, (h, w))]
        out[np.broadcast_to(rim, (h, w))] = np.array(PALETTE["paper_hi"], dtype=np.float32)
        if np.any(shad):
            atten = np.clip((dist - 4.0) / 26.0, 0.35, 1.0)[:, :, None]
            out = np.where(shad[:, :, None], out * atten, out)
        return np.clip(out, 0, 255).astype(np.uint8)

    if name == "split_invert":
        # Exact V1 signature: horizontal 50/50 split with luminance-inverted band flash!
        e = ease_in_out_cubic(u)
        split_y = int(h * 0.50)
        out = a.copy()
        if u < 0.5:
            inv_top = 255 - a[:split_y]
            mix = clamp(u * 2.0)
            out[:split_y] = np.clip(a[:split_y] * (1 - mix) + inv_top * mix, 0, 255).astype(np.uint8)
            shift = int(w * (u * 0.15))
            out[split_y:] = np.roll(b[split_y:], shift, axis=1)
        else:
            out[:] = b
            rem = (1.0 - u) * 2.0
            band_h = max(1, int(split_y * rem))
            out[split_y - band_h:split_y] = 255 - b[split_y - band_h:split_y]
        return out

    if name == "glitch_invert":
        # Exact V2 30.80s signature: invert flash + horizontal slice shift + RGB split
        out = (a if u < 0.5 else b).copy()
        if 0.15 < u < 0.85:
            rng = np.random.default_rng(int(u * 1000))
            if 0.32 < u < 0.68:
                out = 255 - out
            for _ in range(8):
                sy = int(rng.integers(0, h - 12))
                sh = int(rng.integers(8, max(16, h // 12)))
                dx = int(rng.integers(-w // 12, w // 12))
                out[sy:min(h, sy + sh)] = np.roll(out[sy:min(h, sy + sh)], dx, axis=1)
            # Chromatic horizontal split
            off = max(4, int(14 * (1 - abs(u - 0.5) * 2)))
            out[:, :, 0] = np.roll(out[:, :, 0], off, axis=1)
            out[:, :, 2] = np.roll(out[:, :, 2], -off, axis=1)
        return out

    if name == "ink_splatter":
        # Organic multi-lobe expanding blot alpha mask (V2 0:51!)
        e = ease_in_out_cubic(u)
        yy, xx = np.mgrid[0:h:4, 0:w:4].astype(np.float32)
        cx, cy = w * 0.5, h * 0.5
        dx, dy = xx - cx, yy - cy
        ang = np.arctan2(dy, dx)
        dist = np.sqrt(dx * dx + dy * dy)
        max_r = math.hypot(w, h) * 0.62
        lobe = 1.0 + 0.18 * np.sin(ang * 7.0 + 1.2) + 0.11 * np.cos(ang * 13.0 - 0.7)
        thresh = max_r * e * lobe
        m_small = np.clip((thresh - dist) / 22.0 + 0.5, 0.0, 1.0)
        m = cv2.resize(m_small, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None]
        return np.clip(a * (1 - m) + b * m, 0, 255).astype(np.uint8)

    if name == "whip_left" or name == "whip_right":
        e = ease_in_out_cubic(u)
        dx = int(w * e)
        out = np.empty_like(a)
        if name == "whip_left":
            if dx < w:
                out[:, :w - dx] = a[:, dx:]
            if dx > 0:
                out[:, w - dx:] = b[:, :dx]
        else:
            if dx < w:
                out[:, dx:] = a[:, :w - dx]
            if dx > 0:
                out[:, :dx] = b[:, w - dx:]
        k = int(1 + 23 * math.sin(math.pi * u))
        if k > 2:
            out = cv2.blur(out, (k, 1))
        return out

    if name == "stretch_cut":
        e = ease_in_out_cubic(u)
        cut_y = int(h * e)
        out = a.copy()
        if cut_y > 0:
            out[:cut_y] = b[:cut_y]
        return out

    if name == "flash_white":
        flash = np.full_like(a, 242)
        if u < 0.5:
            m = ease_out_cubic(u * 2.0)
            return np.clip(a * (1 - m) + flash * m, 0, 255).astype(np.uint8)
        m = ease_out_cubic((u - 0.5) * 2.0)
        return np.clip(flash * (1 - m) + b * m, 0, 255).astype(np.uint8)

    return b if u >= 0.5 else a


KNOWN_SCENES = {
    "title_echo", "halftone_dossier", "article_highlight", "marquee_focus",
    "stat_slam", "diagram_flow", "diagram_rays", "compare_cards",
    "tile_slam", "scramble_text", "media_showcase",
}
KNOWN_TRANSITIONS = {
    "cut", "fade", "flash_white", "split_invert", "glitch_invert", "stretch_cut",
    "whip_left", "whip_right", "ink_splatter", "torn_wipe", "push_left", "push_up", "zoom_blur",
}


def _collect_media_refs(sc: dict) -> list[str]:
    refs: list[str] = []
    for k in ("image", "clip"):
        if sc.get(k):
            refs.append(str(sc[k]))
    for k in ("images",):
        for item in (sc.get(k) or []):
            if item:
                refs.append(str(item))
    for k in ("nodes", "cards"):
        for obj in (sc.get(k) or []):
            if isinstance(obj, dict):
                for mk in ("image", "clip"):
                    if obj.get(mk):
                        refs.append(str(obj[mk]))
    return refs


KNOWN_SCENE_KEYS = {
    "type", "duration", "transition", "accent", "shape", "theme",
    "title", "subtitle", "narration", "voice_rate", "voice_pitch",
    "image", "images", "clip", "clip_start", "clip_end",
    "stroke", "source", "highlight", "focus_x", "focus_y", "badge",
    "value", "unit", "kicker", "nodes", "cards", "pills", "desaturate",
    "left_label", "left_metric", "right_label", "right_metric",
    "caption_y", "caption_x",
    "subtitle_en", "caption_text", "narration_lang", "tts_voice",
    "image_prompt", "visual", "visual_style", "head_image", "tail_image",
    "delta", "chain_from_prev", "role", "perspective", "lighting", "harmony",
}


def _check_media_file(path: Path) -> str | None:
    """Return error reason if path is missing, a directory, or corrupt image/video."""
    if not path.exists():
        return "missing"
    if path.is_dir():
        return "is a directory, not a file"
    ext = path.suffix.lower()
    if ext in VIDEO_EXTS:
        cap = cv2.VideoCapture(str(path))
        ok = cap.isOpened()
        if ok:
            ok, fr = cap.read()
            ok = bool(ok and fr is not None)
        cap.release()
        return None if ok else "corrupt or unreadable video"
    try:
        with Image.open(path) as im:
            im.verify()
        return None
    except Exception:
        return "corrupt or unreadable image"


def validate_storyboard(sb: Any, assets_dir: Path | None = None,
                        strict: bool = True, check_narration: bool = True,
                        base_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """Comprehensive preflight validation returning (errors, warnings)."""
    import difflib
    errors: list[str] = []
    warns: list[str] = []
    target = errors if strict else warns

    if not isinstance(sb, dict):
        return (["Storyboard root must be a JSON object ({...}), not a list or value."], [])

    # Boolean type checks
    for bk in ("captions", "music"):
        if bk in sb and not isinstance(sb[bk], bool):
            errors.append(f"'{bk}' must be a boolean (true/false), got {type(sb[bk]).__name__} ({sb[bk]!r}).")

    # FPS numeric & range check
    if "fps" in sb:
        fv = sb["fps"]
        if isinstance(fv, bool) or not isinstance(fv, (int, float)) or not (1 <= float(fv) <= 120):
            errors.append(f"'fps' must be a number between 1 and 120, got {fv!r}.")

    # Aspect check (reject explicit null AND invalid strings like 21:9!)
    if "aspect" in sb:
        if sb["aspect"] is None:
            errors.append("'aspect' cannot be null. Omit it or use 16:9, 9:16, 4:5, or 1:1.")
        else:
            try:
                resolve_aspect(sb["aspect"])
            except ValueError as e:
                errors.append(str(e))

    fp = sb.get("font_pair")
    if fp is not None:
        fp_key = str(fp).lower() if not isinstance(fp, dict) else ""
        if not isinstance(fp, dict) and fp_key in FONT_PAIRINGS:
            pass  # Built-in lean-core pairing — zero extra import
        elif _extra_exists("font_pairing"):
            fp_mod = _load_extra("font_pairing")
            all_pairs = fp_mod.list_all_pairings()
            if isinstance(fp, dict):
                spec = fp_mod.synthesize_font_pair(fp)
                warns.extend(spec.get("warnings") or [])
            elif fp_key not in all_pairs:
                spec = fp_mod.synthesize_font_pair(str(fp))
                if spec.get("matched_any"):
                    warns.append(f"Dynamic font pair synthesized for '{fp}' -> {spec.get('resolved_roles')} (technique={spec.get('technique')})")
                    warns.extend(spec.get("warnings") or [])
                else:
                    target.append(f"Unknown font_pair '{fp}'. Valid: {', '.join(sorted(all_pairs))}")
        else:
            target.append(
                f"Unknown built-in font_pair '{fp}'. Valid: {', '.join(sorted(FONT_PAIRINGS))} "
                "(install optional extras/font_pairing.py for unlisted/OS fonts)."
            )

    pr = sb.get("preset")
    if pr is not None and not (PRESETS_DIR / f"{str(pr).lower().replace('-', '_')}.json").exists():
        errors.append(f"Unknown preset '{pr}'. Valid: minimal, funky, high_impact, business")

    # Optional audio_ref / music_track existence check
    if base_dir is not None:
        for ak in ("music_track", "audio_ref"):
            av_raw = sb.get(ak)
            if av_raw is not None:
                ap = Path(str(av_raw))
                if not ap.is_absolute():
                    ap = (base_dir / ap).resolve()
                if not (ap.exists() and ap.is_file()):
                    errors.append(f"Missing {ak} file '{av_raw}' (looked in {ap}).")

    scenes = sb.get("scenes")
    if not isinstance(scenes, list) or len(scenes) == 0:
        errors.append("'scenes' must be a non-empty JSON array ([...]).")
        return errors, warns

    total_words = 0
    for i, sc in enumerate(scenes, start=1):
        if not isinstance(sc, dict):
            errors.append(f"Scene {i} must be a JSON object ({{...}}), got {type(sc).__name__}.")
            continue

        # Typo key check (catches 'narations' instead of 'narration', etc.!)
        for k in sc.keys():
            if k not in KNOWN_SCENE_KEYS:
                hint = difflib.get_close_matches(k, sorted(KNOWN_SCENE_KEYS), n=1, cutoff=0.72)
                msg = f"Scene {i}: unknown key '{k}'" + (f" (did you mean '{hint[0]}'?)" if hint else "")
                target.append(msg)

        if "type" not in sc or not sc.get("type"):
            target.append(f"Scene {i}: missing required field 'type'.")
        else:
            st = sc["type"]
            if st not in KNOWN_SCENES:
                target.append(f"Scene {i}: unknown type '{st}'. Valid: {', '.join(sorted(KNOWN_SCENES))}")

        tr = sc.get("transition")
        if tr is not None and tr not in KNOWN_TRANSITIONS:
            target.append(f"Scene {i}: unknown transition '{tr}'. Valid: {', '.join(sorted(KNOWN_TRANSITIONS))}")

        narr = sc.get("narration")
        narr_str = narr.strip() if isinstance(narr, str) else ""
        if narr is not None and not isinstance(narr, str):
            errors.append(f"Scene {i}: 'narration' must be a string.")
        elif not narr_str:
            suffix = "will render a silent hold" if check_narration else "silent hold; --no-tts active"
            warns.append(f"Scene {i}: missing or empty 'narration' ({suffix}).")
        wc = len(narr_str.split())
        total_words += wc
        if wc > 65:
            warns.append(
                f"Scene {i}: long narration ({wc} words, ~{wc / 2.5:.0f}s). Consider splitting or trimming."
            )
        # English-only subtitle default warning when non-English narration lacks subtitle_en
        # (Emoji/Symbol characters in English text must NOT trigger a non-English warning!)
        sub_lang = str(sb.get("subtitle_lang", "en")).lower()
        if sub_lang == "en" and narr_str and not (sc.get("subtitle_en") or sc.get("caption_text")):
            narr_script = has_unsupported_script(narr_str)
            if has_devanagari(narr_str) or (narr_script is not None and narr_script != "Emoji/Symbol"):
                warns.append(f"Scene {i}: non-English narration without 'subtitle_en' — add 'subtitle_en' to keep subtitles in English by default.")
        # Hook psychology warning on Beat 1 (avoid slow generic intros!)
        if i == 1 and narr_str:
            low_n = narr_str.lower()
            for cliché in ("hi everyone", "hello guys", "hey guys", "welcome back", "in this video", "today i will show", "today i'm going to show"):
                if low_n.startswith(cliché):
                    warns.append(f"Scene 1: weak intro hook ('{cliché}...') — open in media res with a broken assumption, failure, or stakes question (see references/retention_editing_guide.md).")
                    break

        # Check unsupported script glyphs (Arabic/CJK/Thai etc.) + Devanagari shaping availability
        for tk in ("title", "subtitle", "unit", "kicker", "narration"):
            val = sc.get(tk)
            if isinstance(val, str):
                bad_sc = has_unsupported_script(val)
                if bad_sc == "Emoji/Symbol":
                    warns.append(f"Scene {i}: '{tk}' contains Emoji/Symbol — stripped from burned-in video frames (kept in .srt subtitles).")
                elif bad_sc:
                    warns.append(f"Scene {i}: '{tk}' contains {bad_sc} text — no bundled fallback font (may show '?' boxes).")
                elif has_devanagari(val) and not _has_raqm():
                    warns.append(f"Scene {i}: '{tk}' contains Devanagari text — glyphs load via NotoSansDevanagari-Bold, but Pillow lacks HarfBuzz/libraqm so conjuncts/matras may mis-order.")

        has_gen_spec = bool(sc.get("image_prompt") or isinstance(sc.get("visual"), dict))
        media_refs = _collect_media_refs(sc)
        st_name = sc.get("type")
        if st_name in ("title_echo", "halftone_dossier", "article_highlight", "marquee_focus", "media_showcase") and not media_refs and not has_gen_spec:
            warns.append(
                f"Scene {i} ({st_name}): no 'image', 'clip', or 'image_prompt' set "
                "(will render an 'ASSET SLOT' placeholder graphic; pass --no-placeholders or --strict to reject)."
            )
        if assets_dir is not None and not has_gen_spec:
            for ref in media_refs:
                p = Path(ref) if Path(ref).is_absolute() else (assets_dir / ref)
                bad = _check_media_file(p)
                if bad:
                    errors.append(f"Scene {i}: missing/invalid media file '{ref}' ({bad}) in {assets_dir}")

    est_total_s = total_words / 2.5
    if total_words > 220:
        warns.append(
            f"Long total narration ({total_words} words, ~{est_total_s:.0f}s / {est_total_s / 60:.1f} min at ~150 WPM)."
        )
    if "fonts" in sb:
        if not isinstance(sb["fonts"], dict):
            errors.append("'fonts' must be a JSON object mapping roles to font names.")
        elif _extra_exists("font_pairing"):
            fp_mod = _load_extra("font_pairing")
            f_spec = fp_mod.synthesize_font_pair(sb["fonts"])
            warns.extend(f_spec.get("warnings") or [])
        else:
            warns.append("'fonts' role overrides require optional extras/font_pairing.py (ignoring overrides).")

    max_dur = sb.get("max_duration")
    if max_dur is not None:
        if isinstance(max_dur, bool) or not isinstance(max_dur, (int, float)) or float(max_dur) <= 0:
            errors.append(f"'max_duration' must be a positive number (seconds), got {max_dur!r}.")
        elif est_total_s > float(max_dur):
            errors.append(
                f"Narration (~{est_total_s:.0f}s, {total_words} words) exceeds storyboard max_duration ({max_dur}s)."
            )
    return errors, warns


# ---------------------------------------------------------------------------
# Usability helpers (--doctor, --init, --validate-only)
# ---------------------------------------------------------------------------
def run_doctor(probe_hw: bool = True) -> dict[str, Any]:
    """Inspect local runtime readiness without leaking secret API key values."""
    tools = {t: bool(shutil.which(t)) for t in ("ffmpeg", "ffprobe", "espeak-ng", "espeak", "say")}
    core_pkgs = {m: bool(importlib.util.find_spec(m)) for m in ("cv2", "PIL", "numpy", "edge_tts")}
    opt_pkgs = {m: bool(importlib.util.find_spec(m)) for m in ("playwright", "google.genai")}
    offline_tts = (
        "Windows SAPI" if sys.platform.startswith("win")
        else ("macOS say" if tools["say"] else ("espeak-ng" if tools["espeak-ng"] else ("espeak" if tools["espeak"] else None)))
    )
    api_keys = {
        k: bool(os.environ.get(k))
        for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "FAL_KEY")
    }
    raqm_ok = _has_raqm()
    hw_enc = detect_hw_encoder() if (probe_hw and tools["ffmpeg"]) else None
    ready = tools["ffmpeg"] and tools["ffprobe"] and all(core_pkgs.values())
    return {
        "ready": ready,
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "ffmpeg": tools["ffmpeg"],
        "ffprobe": tools["ffprobe"],
        "hw_encoder": hw_enc,
        "core_packages": core_pkgs,
        "optional_packages": opt_pkgs,
        "pil_raqm_hindi_shaping": raqm_ok,
        "offline_tts": offline_tts,
        "api_keys_configured": api_keys,
        "extras_available": {
            m: _extra_exists(m)
            for m in ("generate_images", "font_pairing", "color_grade", "fetch_images")
        },
    }


def init_project(target_dir: Path, preset_name: str = "high_impact",
                 platform_name: str | None = None,
                 aspect: str | None = None) -> Path:
    """Scaffold <target_dir>/assets/ and a minimal, ready-to-render storyboard.json."""
    target_dir = target_dir.resolve()
    (target_dir / "assets").mkdir(parents=True, exist_ok=True)
    sb_file = target_dir / "storyboard.json"
    if sb_file.exists():
        raise FileExistsError(f"Refusing to overwrite existing {sb_file}")
    plat_cfg = PLATFORM_EXPORTS.get(platform_name or "youtube", PLATFORM_EXPORTS["youtube"])
    preset = load_preset(preset_name) or {}
    resolved_aspect = resolve_aspect(aspect or (plat_cfg["aspect"] if platform_name else preset.get("aspect", "16:9")))
    starter = {
        "preset": preset_name,
        "aspect": resolved_aspect,
        "fps": int(preset.get("fps", 30)),
        "vibe": "auto",
        "captions": True,
        "subtitle_lang": "en",
        "scenes": [
            {
                "type": "scramble_text",
                "title": target_dir.name.replace("_", " ").replace("-", " ").upper()[:22] or "YOUR PROJECT",
                "narration": "Most demos bury the point. Here is what matters in twenty seconds.",
            },
            {
                "type": "diagram_flow",
                "transition": "split_invert",
                "theme": "paper",
                "title": "HOW IT WORKS",
                "subtitle": "Drop screenshots or clips into assets/ and reference them by filename.",
                "nodes": [
                    {"label": "Input", "sub": "Your project"},
                    {"label": "Process", "sub": "Key step"},
                    {"label": "Result", "sub": "Clear payoff"},
                ],
                "narration": "Start with the input, show the core step, and land cleanly on the result.",
            },
            {
                "type": "stat_slam",
                "transition": "flash_white",
                "kicker": "RESULT",
                "value": "10x",
                "unit": "Faster demo workflow",
                "narration": "One short storyboard turns raw assets into a finished video.",
            },
        ],
    }
    sb_file.write_text(json.dumps(starter, indent=2) + "\n", encoding="utf-8")
    return sb_file


# ---------------------------------------------------------------------------
# Main render pipeline
# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(
        description="Render storyboard.json (or project folder) to a BT.709 stereo H.264 MP4.",
        epilog="Quick start: render_video.py --doctor  |  render_video.py --init my_demo  |  render_video.py my_demo --validate-only",
    )
    ap.add_argument("storyboard", nargs="?", help="Path to storyboard.json or a folder containing it")
    ap.add_argument("output", nargs="?", help="Output .mp4 path (defaults to <folder>/output.mp4)")
    g_wf = ap.add_argument_group("Workflow & Preflight")
    g_wf.add_argument("--doctor", action="store_true", help="Check ffmpeg, Python deps, Hindi shaping (raqm), offline TTS, HW encoder, and API keys")
    g_wf.add_argument("--init", metavar="DIR", help="Scaffold a starter <DIR>/storyboard.json + assets/ folder")
    g_wf.add_argument("--validate-only", "--dry-run", dest="validate_only", action="store_true",
                      help="Validate storyboard and print resolved settings/runtime estimate without rendering")
    g_wf.add_argument("--allow-placeholders", action="store_true",
                      help="Allow rendering wireframe placeholder cards for missing image files")
    g_wf.add_argument("--lenient", action="store_true",
                      help="Warn instead of failing on unknown scene types/transitions/font_pair")
    g_wf.add_argument("--strict-narration", action="store_true",
                      help="Fail (exit 2) if any scene has empty narration while TTS is enabled")

    g_fmt = ap.add_argument_group("Style & Format")
    g_fmt.add_argument("--preset", choices=["minimal", "funky", "high_impact", "business"],
                       help="Override preset (minimal | funky | high_impact | business)")
    g_fmt.add_argument("--platform", choices=list(PLATFORM_EXPORTS.keys()), default=None,
                       help="Export target preset & default aspect (youtube|x|web=16:9, reel|tiktok=9:16)")
    g_fmt.add_argument("--aspect", default=None,
                       help="Aspect ratio for --init / knit.py new (16:9|9:16|4:5|1:1 or alias)")
    g_fmt.add_argument("--hw", action="store_true", help="Probe & auto-use GPU H.264 encoder if working, else libx264")
    g_fmt.add_argument("--safe-zones", action="store_true", help="Draw UI safe-zone guides (preview only!)")
    g_fmt.add_argument("--preview", action="store_true", help="Fast half-res preview")

    g_aud = ap.add_argument_group("Audio & Narration")
    g_aud.add_argument("--tts-engine", choices=["auto", "edge", "offline", "none"], default="auto",
                       help="TTS backend: auto (edge -> local OS fallback), edge, offline (SAPI/say/espeak), none")
    g_aud.add_argument("--strict-tts", action="store_true",
                       help="Fail on TTS failure (now the default; kept for CLI backwards compatibility)")
    g_aud.add_argument("--allow-silent-tts", action="store_true",
                       help="Allow continuing with silent fallback if all TTS engines fail")
    g_aud.add_argument("--no-tts", action="store_true", help="Alias for --tts-engine none")
    g_aud.add_argument("--no-sfx", action="store_true", help="Skip procedural SFX/ambient bed")
    g_aud.add_argument("--narration-lang", default=None, help="Spoken TTS language code (en|hi|hinglish|es|fr|de|ja|...)")
    g_aud.add_argument("--subtitle-lang", choices=["en", "match"], default=None,
                       help="Subtitle language policy (default: en — English subtitles even when TTS speaks another language)")

    g_img = ap.add_argument_group("Optional Extras (extras/ — opt-in only, never auto-run)")
    g_img.add_argument("--with-image-gen", action="store_true", help="Opt in to running extras/generate_images.py for scenes with image_prompt/visual")
    g_img.add_argument("--image-engine", choices=["auto", "nano_banana", "gemini", "imagen", "fal", "wikimedia", "procedural"],
                       help="Opt in & select image backend for image_prompt/visual scenes (implies --with-image-gen)")
    g_img.add_argument("--image-model", default="nano_banana_3",
                       help="Nano Banana model key or ID (nano_banana_3|nano_banana_pro|nano_banana_2|nano_banana_1)")
    g_img.add_argument("--visual-style", help="Visual craft style from presets/visual_styles.json")
    g_img.add_argument("--qa-continuity", action="store_true", help="Run OpenCV/LAB Head-Tail continuity QA")
    g_img.add_argument("--match-tone", type=float, default=0.0, help="Subtle LAB tone match (0.0-1.0) toward Head frame")
    g_img.add_argument("--no-gen", action="store_true", help="Skip image generation even if --with-image-gen is set")
    g_img.add_argument("--regenerate", action="store_true", help="Force-regenerate image_prompt/visual plates ignoring cache hash")
    g_img.add_argument("--debug-overlay", action="store_true", help="Draw STYLE | PERSPECTIVE | ROLE debug tag on procedural images")
    g_img.add_argument("--require-api-images", action="store_true", help="Fail (exit 4) instead of falling back to procedural plates when no API key is set")
    g_img.add_argument("--allow-fal-upload", action="store_true", help="Explicitly confirm sending prompt data externally to https://fal.run/")
    g_img.add_argument("--no-placeholders", action="store_true", help="Fail (exit 3) if a media-backed scene omits image/clip/image_prompt ('ASSET SLOT')")
    g_img.add_argument("--strict", action="store_true", help="Enable all strict gates (--strict-narration, --no-placeholders, --require-api-images)")
    g_img.add_argument("--color-grade", default=None,
                       help="Optional Rec.709 LUT grade via extras/color_grade.py (default: none — clean neutral output)")
    args = ap.parse_args()

    if args.doctor:
        info = run_doctor()
        print("=== Knit Doctor ===")
        print(f"  Status        : {'READY' if info['ready'] else 'MISSING REQUIRED TOOLS/PACKAGES'}")
        print(f"  Python        : {info['python']} ({info['platform']})")
        print(f"  ffmpeg/ffprobe: {'OK' if info['ffmpeg'] else 'MISSING'} / {'OK' if info['ffprobe'] else 'MISSING'}")
        print(f"  HW H.264      : {info['hw_encoder'] or 'none (uses libx264)'}")
        print(f"  Core pkgs     : {info['core_packages']}")
        print(f"  Optional pkgs : {info['optional_packages']}")
        print(f"  Hindi shaping : {'OK (libraqm/HarfBuzz)' if info['pil_raqm_hindi_shaping'] else 'missing libraqm (glyphs load, conjuncts may mis-order)'}")
        print(f"  Offline TTS   : {info['offline_tts'] or 'unavailable'}")
        print(f"  API keys set  : {info['api_keys_configured']}")
        print(f"  Optional extra: {info['extras_available']}")
        return 0 if info["ready"] else 1

    if args.init:
        try:
            sb_file = init_project(Path(args.init), preset_name=args.preset or "high_impact",
                                   platform_name=args.platform, aspect=args.aspect)
        except FileExistsError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 1
        print(f"Scaffolded starter project: {sb_file}")
        print(f"Next: drop images/clips into {sb_file.parent / 'assets'}, then run:")
        print(f"  python \"{Path(__file__).resolve()}\" \"{sb_file.parent}\" --validate-only")
        print(f"  python \"{Path(__file__).resolve()}\" \"{sb_file.parent}\" --preview")
        return 0

    if not args.storyboard:
        ap.print_usage(sys.stderr)
        print("ERROR: Provide a storyboard path, or use --doctor / --init DIR.", file=sys.stderr)
        return 1

    if not args.validate_only and not shutil.which("ffmpeg"):
        print("ERROR: ffmpeg not found in PATH (run --doctor to check setup).", file=sys.stderr)
        return 1

    sb_path = Path(args.storyboard).resolve()
    if sb_path.is_dir():
        sb_path = sb_path / "storyboard.json"
    if not sb_path.exists() or not sb_path.is_file():
        print(f"ERROR: Storyboard file not found: {sb_path}", file=sys.stderr)
        return 1
    out_path = Path(args.output).resolve() if args.output else (sb_path.parent / "output.mp4")
    if out_path.suffix.lower() not in (".mp4",) and not args.lenient:
        print(f"ERROR: Unsupported output extension '{out_path.suffix}'. Use '.mp4' (or pass --lenient).", file=sys.stderr)
        return 1
    if not args.validate_only:
        out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        sb = json.loads(sb_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        print(f"ERROR: Malformed JSON in {sb_path}: {e.msg} (line {e.lineno}, col {e.colno})", file=sys.stderr)
        return 1

    if not isinstance(sb, dict):
        print(f"ERROR: Storyboard root must be a JSON object ({{...}}), got {type(sb).__name__}.", file=sys.stderr)
        return 1

    base_dir = sb_path.parent
    assets_dir = Path(sb.get("assets_dir", base_dir / "assets"))
    if not assets_dir.is_absolute():
        assets_dir = (base_dir / assets_dir).resolve()

    # Run complete validation BEFORE any preset/fps/scene parsing so zero tracebacks leak!
    tts_engine = "none" if args.no_tts else args.tts_engine
    errors, warns = validate_storyboard(
        sb, assets_dir=assets_dir, strict=not args.lenient,
        check_narration=(tts_engine != "none"), base_dir=base_dir,
    )
    if args.strict:
        args.strict_narration = True
        args.no_placeholders = True
        args.require_api_images = True
    if args.no_placeholders:
        kept_w = []
        for wn in warns:
            if "'ASSET SLOT'" in wn:
                errors.append(wn)
            else:
                kept_w.append(wn)
        warns = kept_w
    if args.allow_placeholders:
        kept = []
        for er in errors:
            if "missing/invalid media file" in er:
                warns.append(er)
            else:
                kept.append(er)
        errors = kept
    for wn in warns:
        print(f"  [warn] {wn}", file=sys.stderr, flush=True)
    if errors:
        for er in errors:
            print(f"ERROR: {er}", file=sys.stderr, flush=True)
        return 3 if any("missing/invalid media file" in e or "Missing " in e or "'ASSET SLOT'" in e for e in errors) else 1

    if args.validate_only:
        p_name = args.preset or sb.get("preset") or "high_impact"
        p_obj = load_preset(p_name) or {}
        pl_name = args.platform or sb.get("platform") or "youtube"
        pl_asp = PLATFORM_EXPORTS.get(pl_name, PLATFORM_EXPORTS["youtube"]).get("aspect", "16:9")
        asp = resolve_aspect(sb["aspect"]) if "aspect" in sb else resolve_aspect(pl_asp if args.platform else p_obj.get("aspect", pl_asp))
        fps_v = int(round(float(sb.get("fps") or p_obj.get("fps", 30))))
        total_w = sum(len((s.get("narration") or "").split()) for s in sb["scenes"] if isinstance(s, dict))
        est_s = total_w / 2.5 if total_w else len(sb["scenes"]) * 3.5
        g_raw = args.color_grade or sb.get("color_grade") or "none"
        if str(g_raw).lower() not in ("", "none") and _extra_exists("color_grade"):
            g_name, _ = _load_extra("color_grade").resolve_grade_profile(g_raw, preset_name=p_name)
        else:
            g_name = "none"
        print(f"VALID: {sb_path} ({len(sb['scenes'])} scenes, {total_w} words, ~{est_s:.1f}s est.)")
        print(f"Plan:  preset={p_name} | platform={pl_name} | aspect={asp} @ {fps_v}fps | grade={g_name} | tts={tts_engine}")
        if warns:
            print(f"Notes: {len(warns)} warning(s) above.")
        return 0

    # Apply modular preset defaults (explicit storyboard keys always win!)
    preset_name = args.preset or sb.get("preset") or "high_impact"
    preset = load_preset(preset_name)
    if preset:
        print(f"Preset: {preset.get('label', preset_name)} ({preset_name})", flush=True)

    # Resolve aspect ratio: explicit storyboard aspect > explicit --platform default > preset default > 16:9
    platform_name = args.platform or sb.get("platform") or "youtube"
    plat_cfg = PLATFORM_EXPORTS.get(platform_name, PLATFORM_EXPORTS["youtube"])
    plat_aspect = plat_cfg.get("aspect", "16:9")
    if "aspect" in sb:
        aspect = resolve_aspect(sb["aspect"])
        if args.platform and aspect != plat_aspect:
            print(f"  [warn] --platform {args.platform} expects {plat_aspect}, but storyboard sets aspect '{aspect}'. Using '{aspect}'.", file=sys.stderr, flush=True)
    elif args.platform:
        aspect = resolve_aspect(plat_aspect)
    else:
        aspect = resolve_aspect(preset.get("aspect", plat_aspect))
    layout = get_layout(aspect)
    if args.preview:
        w = int(layout.get("preview_width", 960))
        h = int(layout.get("preview_height", 540))
    else:
        w = int(layout.get("width", 1920))
        h = int(layout.get("height", 1080))
    print(f"Format: {aspect} ({layout.get('label', aspect)}) -> {w}x{h}", flush=True)
    fps = int(round(float(sb.get("fps") or preset.get("fps", 30))))
    voice = sb.get("voice", "en-US-AndrewMultilingualNeural")
    rate = sb.get("voice_rate", "+8%")
    show_captions = bool(sb.get("captions", True))
    accent = sb.get("accent") or preset.get("accent", "green")
    global ACTIVE_FONT_PAIR, ACTIVE_FONT_SPEC
    req_fp = sb.get("font_pair")
    req_overrides = sb.get("fonts") if isinstance(sb.get("fonts"), dict) else None
    builtin_fp = (
        str(req_fp or preset.get("font_pair", "swiss")).lower()
        if not isinstance(req_fp, dict)
        else ""
    )
    if req_overrides is None and builtin_fp in FONT_PAIRINGS:
        ACTIVE_FONT_PAIR = builtin_fp
        ACTIVE_FONT_SPEC = {}
        get_font.cache_clear()
        print(f"Fonts: {ACTIVE_FONT_PAIR} [builtin]", flush=True)
    else:
        fp_mod = _load_extra("font_pairing")
        ACTIVE_FONT_SPEC = fp_mod.resolve_font_pair(
            req_fp,
            preset_default=preset.get("font_pair", "swiss"),
            role_overrides=req_overrides,
        )
        ACTIVE_FONT_PAIR = ACTIVE_FONT_SPEC.get("name", "swiss")
        get_font.cache_clear()
        print(f"Fonts: {ACTIVE_FONT_PAIR} [{ACTIVE_FONT_SPEC.get('_origin', 'builtin')}] "
              f"technique={ACTIVE_FONT_SPEC.get('technique', 'editorial_authority')}", flush=True)
        for fw in (ACTIVE_FONT_SPEC.get("warnings") or []):
            print(f"  [font] {fw}", file=sys.stderr)
    enable_bed = bool(sb.get("music", True)) and not args.no_sfx

    work_dir = out_path.parent / ".render_cache"
    work_dir.mkdir(parents=True, exist_ok=True)
    scenes = sb["scenes"]

    # Optional image generation — NEVER runs silently; requires explicit --with-image-gen or --image-engine
    has_img_prompts = any(sc.get("image_prompt") or isinstance(sc.get("visual"), dict) for sc in scenes)
    want_img_gen = bool(args.with_image_gen or args.image_engine) and not args.no_gen
    if has_img_prompts and not want_img_gen:
        print("  [warn] Storyboard contains 'image_prompt'/'visual' scenes, but optional image generation is off by default. "
              "Run 'python extras/generate_images.py --storyboard <path>' manually, or pass --with-image-gen.",
              file=sys.stderr, flush=True)
    elif has_img_prompts and want_img_gen:
        gimg = _load_extra("generate_images")
        img_eng = args.image_engine or sb.get("image_engine") or "auto"
        img_model = args.image_model if args.image_model != "nano_banana_3" else sb.get("image_model", "nano_banana_3")
        img_style = args.visual_style or sb.get("visual_style")
        mt = args.match_tone if args.match_tone > 0.0 else float(sb.get("match_tone", 0.0))
        try:
            gen_recs = gimg.ensure_storyboard_images(
                sb, assets_dir, engine=img_eng, model=img_model, style=img_style,
                video_preset=preset_name, aspect=aspect, match_tone=mt,
                qa_continuity=args.qa_continuity or bool(sb.get("qa_continuity", False)),
                debug_overlay=bool(args.debug_overlay),
                force=bool(args.regenerate),
                allow_procedural_fallback=not bool(args.require_api_images),
                allow_fal_upload=bool(args.allow_fal_upload),
            )
        except RuntimeError as e:
            print(f"ERROR: {e}", file=sys.stderr, flush=True)
            return 4
        if gen_recs:
            print(f"Generated/verified {len(gen_recs)} visual plate(s) (engine={img_eng}):", flush=True)
            for gr in gen_recs:
                qa_s = f" QA={gr['qa']['status']}({gr['qa']['score']})" if gr.get("qa") else ""
                print(f"  [{gr['id']}] {gr['file']} ({gr['model']}, {gr['style']}/{gr['perspective']}, role={gr['role']}){qa_s}", flush=True)

    # Resolve behavioral audio vibe + optional reference track analysis / music remix
    ref_profile = None
    ref_raw = sb.get("audio_ref")
    if ref_raw:
        ref_path = Path(ref_raw) if Path(ref_raw).is_absolute() else (base_dir / ref_raw).resolve()
        try:
            ref_profile = av.analyze_audio_vibe(ref_path)
            print(f"Audio ref profile: vibe={ref_profile['vibe']} bpm={ref_profile['tempo_bpm']} "
                  f"arousal={ref_profile['arousal']} brightness={ref_profile['brightness']}", flush=True)
        except Exception as e:
            print(f"  [warn] audio_ref skipped: {e}", file=sys.stderr)

    vibe_cfg = str(sb.get("vibe") or preset.get("vibe") or "auto").lower()
    if vibe_cfg == "auto" or vibe_cfg not in av.VIBE_PROFILES:
        vibe = ref_profile["vibe"] if ref_profile else av.detect_storyboard_vibe(sb)
    else:
        vibe = vibe_cfg

    # Fill missing per-scene shape/transition from preset pools for cohesive look
    p_shapes = preset.get("shapes") or []
    p_trans = preset.get("transitions") or []
    for idx_s, sc in enumerate(scenes):
        if p_shapes and "shape" not in sc:
            sc["shape"] = p_shapes[idx_s % len(p_shapes)]
        if idx_s > 0 and p_trans and "transition" not in sc:
            sc["transition"] = p_trans[(idx_s - 1) % len(p_trans)]

    music_raw = sb.get("music_track")
    music_track = None
    if music_raw:
        mp = Path(music_raw) if Path(music_raw).is_absolute() else (base_dir / music_raw).resolve()
        if mp.exists():
            music_track = mp
        else:
            print(f"  [warn] music_track not found: {mp}", file=sys.stderr)

    tts_engine = "none" if args.no_tts else args.tts_engine
    empty_narr_scenes = [i + 1 for i, s in enumerate(scenes) if not (s.get("narration") or "").strip()]
    if tts_engine != "none" and empty_narr_scenes:
        print(f"NARRATION_WARNING: {len(empty_narr_scenes)}/{len(scenes)} scene(s) have empty narration and will render as silent holds (scenes: {empty_narr_scenes}; pass --strict-narration or --strict to fail).", file=sys.stderr, flush=True)
        if args.strict_narration:
            print("ERROR: Empty narration rejected under --strict-narration.", file=sys.stderr, flush=True)
            return 2
    narration_lang = str(args.narration_lang or sb.get("narration_lang") or "en").lower()
    subtitle_lang = str(args.subtitle_lang or sb.get("subtitle_lang") or "en").lower()
    active_grade = args.color_grade or sb.get("color_grade") or "none"
    if str(active_grade).lower() not in ("", "none"):
        cg = _load_extra("color_grade")
        g_name, _ = cg.resolve_grade_profile(active_grade, preset_name=preset_name)
    else:
        g_name = "none"
    print(f"Vibe: {vibe} | Grade: {g_name} | Narr: {narration_lang} | Subs: {subtitle_lang} | Music: {music_track.name if music_track else 'procedural'} | TTS: {tts_engine}", flush=True)
    print(f"Synthesizing narration for {len(scenes)} scenes...", flush=True)
    tts_recs = synthesize_scene_audio(scenes, work_dir, voice, rate, use_tts=(tts_engine != "none"),
                                      vibe=vibe, ref_profile=ref_profile,
                                      explicit_rate=("voice_rate" in sb), tts_engine=tts_engine,
                                      narration_lang=narration_lang, subtitle_lang=subtitle_lang)
    silent_scenes = [i + 1 for i, r in enumerate(tts_recs) if r.get("tts_status") == "silent_fallback"]
    if silent_scenes:
        reasons = sorted({str(r.get("tts_error") or "unknown error") for r in tts_recs if r.get("tts_status") == "silent_fallback"})
        detail = "; ".join(reasons)
        msg = f"TTS_WARNING: {len(silent_scenes)}/{len(scenes)} scene(s) fell back to SILENCE (scenes: {silent_scenes}) — {detail}."
        print(msg, file=sys.stderr, flush=True)
        if not args.allow_silent_tts:
            print(f"ERROR: Narration failed ({detail}). Fix network/TTS, install espeak-ng/espeak for --tts-engine offline, "
                  "or pass --allow-silent-tts to override.", file=sys.stderr, flush=True)
            return 2

    # Snap each scene duration to exact integer frame boundaries (zero cumulative A/V drift!)
    scene_starts: list[float] = []
    timeline: list[dict[str, Any]] = []
    cur_frame = 0
    for i, (sc, rec) in enumerate(zip(scenes, tts_recs)):
        n_fr = max(1, int(round(rec["duration"] * fps)))
        snapped_dur = n_fr / fps
        rec["duration"] = snapped_dur
        rec["n_frames"] = n_fr
        start_s = cur_frame / fps
        scene_starts.append(start_s)
        timeline.append({
            "index": i + 1, "type": sc.get("type", "media_showcase"),
            "transition": sc.get("transition", "split_invert") if i > 0 else "cut",
            "start_frame": cur_frame, "end_frame": cur_frame + n_fr,
            "start_s": round(start_s, 3), "duration_s": round(snapped_dur, 3),
            "word_timings": len(rec["words"]),
            "tts_status": rec.get("tts_status", "none"),
        })
        cur_frame += n_fr
    total_dur = cur_frame / fps
    (work_dir / "timeline.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")

    wav_path = work_dir / "mix.wav"
    print(f"Building stereo audio track ({total_dur:.1f}s)...", flush=True)
    build_audio_track(wav_path, total_dur, scene_starts, scenes, tts_recs,
                      enable_sfx=not args.no_sfx, enable_bed=enable_bed,
                      vibe=vibe, music_track=music_track, ref_profile=ref_profile)

    # Export clean .srt sidecar subtitles (toggleable CC on YouTube / post-edit!)
    srt_path = out_path.with_suffix(".srt")
    write_srt(srt_path, scene_starts, tts_recs,
              max_words=int(preset.get("caption_max_words", 6)),
              max_chars=int(preset.get("caption_max_chars", 38)))

    # Two-pass loudnorm (accurate -16 LUFS, zero opening pump) + BT.709 color tags + platform preset!
    loud_filter = measure_loudnorm(wav_path)
    plat = PLATFORM_EXPORTS.get(platform_name, PLATFORM_EXPORTS["youtube"])
    hw_enc = detect_hw_encoder() if args.hw else None
    if args.hw and not hw_enc:
        print("  [warn] No working hardware H.264 encoder detected — falling back to libx264.", file=sys.stderr, flush=True)
    if hw_enc:
        v_codec = ["-c:v", hw_enc, "-b:v", "6000k" if platform_name in ("x", "web") else "10000k"]
    elif args.preview:
        v_codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                   "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709"]
    else:
        v_codec = ["-c:v", "libx264", *plat["v_args"],
                   "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709"]

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-i", str(wav_path),
        *v_codec, "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-af", loud_filter,
        "-c:a", "aac", "-b:a", plat["a_bitrate"], "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    renderer = Renderer(w, h, fps, AssetCache(assets_dir), global_accent=accent, preset=preset,
                        layout=layout, show_safe_zones=bool(args.safe_zones and args.preview),
                        color_grade=active_grade)

    print(f"Rendering {len(scenes)} scenes [{platform_name}/{hw_enc or 'libx264'}] {w}x{h} @ {fps}fps -> {out_path.name}", flush=True)
    prev_tail: np.ndarray | None = None
    frames_written = 0
    total_frames = sum(r["n_frames"] for r in tts_recs)
    t_render0 = time.monotonic()
    qa_tiles: list[tuple[str, np.ndarray]] = []
    poster_saved = False

    pipe_broken = False
    render_err: Exception | None = None
    try:
        for i, (sc, rec) in enumerate(zip(scenes, tts_recs)):
            dur = rec["duration"]
            n_frames = rec["n_frames"]
            mid_fi = min(n_frames - 1, max(0, int(n_frames * 0.55)))
            tr_name = sc.get("transition", "split_invert") if i > 0 else "cut"
            tr_n = min(n_frames // 2, transition_frames_count(tr_name, fps))
            t_sc0 = time.monotonic()

            for fi in range(n_frames):
                t_local = fi / fps
                frame = renderer.render_scene(sc, t_local, dur, rec["words"], show_captions=show_captions)
                if fi < tr_n and prev_tail is not None:
                    frame = apply_transition(tr_name, prev_tail, frame, (fi + 1) / (tr_n + 1))
                try:
                    proc.stdin.write(frame.tobytes())
                except BrokenPipeError:
                    pipe_broken = True
                    break
                frames_written += 1
                if fi == mid_fi:
                    thumb = cv2.resize(frame, (480, 270) if w >= h else (270, 480), interpolation=cv2.INTER_AREA)
                    qa_tiles.append((f"{i+1}:{sc.get('type', 'scene')}", thumb))
                    if i == 0 and not poster_saved:
                        Image.fromarray(frame).save(work_dir / "poster.png")
                        poster_saved = True
                if fi == n_frames - 1:
                    prev_tail = frame
            elapsed = max(0.001, time.monotonic() - t_render0)
            sc_s = time.monotonic() - t_sc0
            rate_fps = frames_written / elapsed
            eta_s = max(0.0, (total_frames - frames_written) / max(0.1, rate_fps))
            eta_txt = f"ETA ~{eta_s:.0f}s" if (frames_written < total_frames and not pipe_broken) else "finalizing"
            print(f"  [{i+1}/{len(scenes)}] {sc.get('type')} ({dur:.2f}s, {n_frames}f, {tr_name}) — {sc_s:.1f}s ({rate_fps:.1f} f/s, {eta_txt})", flush=True)
            if pipe_broken:
                break
    except Exception as e:
        render_err = e
    finally:
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except Exception:
            pass
        renderer.assets.close()
        if render_err is not None:
            proc.terminate()
        rc = proc.wait()
    if render_err is not None:
        print(f"ERROR: Render failed: {render_err}", file=sys.stderr)
        return 1
    if pipe_broken or rc != 0:
        print(f"ERROR: ffmpeg exited with {rc}", file=sys.stderr)
        return rc or 1

    # Zero-cost QA contact sheet captured straight from RAM during render!
    if qa_tiles:
        cols = min(4, len(qa_tiles))
        rows = (len(qa_tiles) + cols - 1) // cols
        th, tw, _ = qa_tiles[0][1].shape
        sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 14))
        sd = ImageDraw.Draw(sheet)
        qf = get_font("mono", 16)
        for idx, (lbl, arr) in enumerate(qa_tiles):
            r, c = divmod(idx, cols)
            sheet.paste(Image.fromarray(arr), (c * tw, r * th))
            sd.rectangle([c * tw + 4, r * th + 4, c * tw + 12 + int(sd.textlength(lbl, font=qf)), r * th + 28],
                         fill=(0, 0, 0))
            sd.text((c * tw + 8, r * th + 6), lbl, fill=(118, 255, 110), font=qf)
        sheet.save(work_dir / "qa_sheet.jpg", quality=88)

    size_mb = out_path.stat().st_size / (1024 * 1024)
    wall_s = time.monotonic() - t_render0
    print(f"DONE: {out_path} ({frames_written} frames, {total_dur:.2f}s, {size_mb:.2f} MB, rendered in {wall_s:.1f}s)", flush=True)
    print(f"QA:   {work_dir / 'qa_sheet.jpg'} | {work_dir / 'poster.png'} | {srt_path.name} | {work_dir / 'timeline.json'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
