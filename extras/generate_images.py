#!/usr/bin/env python3
"""Knit image & graphic generation module (Nano Banana + Imagen + Fal + Wikimedia + Procedural).

Built around three core pillars:
  1. Classical visual craft (1/2/3-point vanishing points, isometric & aerial perspective,
     Rembrandt/tenebrist chiaroscuro, fat-over-lean oil glazing, alla prima impasto,
     3-value notan massing, 60-30-10 color harmony, and Knit caption safe zones).
  2. Deterministic Head-Tail continuity (World Bible, Shot N Tail -> Shot N+1 Head
     reference chaining, delta-only prompting, and persistent assets/continuity.json).
  3. Zero-token OpenCV/LAB Continuity QA + optional Reinhard LAB tone harmonization.

Usage:
  python generate_images.py --list-styles
  python generate_images.py --prompt "Brass astrolabe on oak table" --style oil_classical --out hero.png
  python generate_images.py --storyboard demo/storyboard.json --qa-continuity --match-tone 0.30
  python generate_images.py --qa-pair head.png tail.png [--aspect 16:9]
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))

_STYLES_JSON = Path(__file__).resolve().parent.parent / "presets" / "visual_styles.json"
_SUPPORTED_ASPECTS = {"16:9", "9:16", "1:1", "4:5", "4:3", "3:4", "21:9"}
GENERATOR_VERSION = "2.0.0"


# ---------------------------------------------------------------------------
# Catalog & color helpers
# ---------------------------------------------------------------------------
def load_visual_catalog() -> dict[str, Any]:
    if _STYLES_JSON.exists():
        return json.loads(_STYLES_JSON.read_text(encoding="utf-8-sig"))
    return {
        "models": {},
        "perspectives": {},
        "lighting": {},
        "color_harmonies": {},
        "styles": {},
        "video_preset_defaults": {},
        "continuity_rules": {},
    }


def _hex_to_rgb(hx: str, fallback: tuple[int, int, int] = (24, 24, 28)) -> tuple[int, int, int]:
    s = str(hx or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return fallback
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return fallback


def _blend_rgb(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, float(t)))
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def _slugify(s: str, limit: int = 36) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:limit] or "plate"


def aspect_to_size(aspect: str = "16:9", long_edge: int = 1280) -> tuple[int, int]:
    ratio_map = {
        "16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1),
        "4:5": (4, 5), "4:3": (4, 3), "3:4": (3, 4), "21:9": (21, 9),
    }
    rw, rh = ratio_map.get(aspect, (16, 9))
    if rw >= rh:
        w = long_edge
        h = int(round(long_edge * rh / rw / 2) * 2)
    else:
        h = long_edge
        w = int(round(long_edge * rw / rh / 2) * 2)
    return max(256, w), max(256, h)


def _has_gemini_key() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))


def _resolve_engine(engine: str | None) -> str:
    eng = (engine or "auto").lower().strip()
    if eng in ("gemini", "nano_banana", "nanobanana"):
        return "nano_banana"
    if eng in ("imagen", "fal", "wikimedia", "procedural"):
        return eng
    if _has_gemini_key():
        return "nano_banana"
    if os.environ.get("FAL_KEY"):
        return "fal"
    return "procedural"


def resolve_style_id(style: str | None = None, video_preset: str | None = None) -> str:
    cat = load_visual_catalog()
    styles = cat.get("styles") or {}
    if style and style in styles:
        return style
    mapped = (cat.get("video_preset_defaults") or {}).get((video_preset or "").lower())
    if mapped and mapped in styles:
        return mapped
    return next(iter(styles.keys()), "oil_classical")


# ---------------------------------------------------------------------------
# First-principles visual prompt compiler (art theory + Head-Tail delta logic)
# ---------------------------------------------------------------------------
def compile_visual_prompt(
    subject_prompt: str,
    *,
    style: str = "oil_classical",
    perspective: str | None = None,
    lighting: str | None = None,
    harmony: str | None = None,
    aspect: str = "16:9",
    role: str = "standalone",
    delta: str | None = None,
    world_bible: dict[str, Any] | None = None,
    subjects_canon: dict[str, str] | None = None,
    has_head_ref: bool = False,
    has_tail_ref: bool = False,
    transparent: bool = False,
    accent_hex: str | None = None,
    safe_zone: bool = True,
) -> dict[str, Any]:
    """Compile a craft-disciplined prompt; switches to delta-only mode when refs are attached."""
    cat = load_visual_catalog()
    rules = cat.get("continuity_rules") or {}
    st = (cat.get("styles") or {}).get(style) or next(iter((cat.get("styles") or {}).values()), {})
    persp_id = perspective or (world_bible or {}).get("perspective") or st.get("perspective", "2_point")
    light_id = lighting or (world_bible or {}).get("lighting") or st.get("lighting", "rembrandt")
    harm_id = harmony or (world_bible or {}).get("harmony") or st.get("harmony", "old_master_umber")

    persp = (cat.get("perspectives") or {}).get(persp_id, {})
    light = (cat.get("lighting") or {}).get(light_id, {})
    harm = dict((cat.get("color_harmonies") or {}).get(harm_id, {}))
    if accent_hex:
        harm["accent"] = accent_hex

    horizon_ratio = float((world_bible or {}).get("horizon_ratio") or persp.get("horizon_ratio", 0.50))
    bottom_pct = int(round((rules.get("safe_zone_bottom_9_16", 0.24) if aspect == "9:16"
                            else rules.get("safe_zone_bottom_16_9", 0.18)) * 100))
    headroom_pct = int(round(rules.get("headroom_top_ratio", 0.08) * 100))
    canon_bits = [f"{k}: {v}" for k, v in (subjects_canon or {}).items()]
    bible_env = (world_bible or {}).get("environment")
    lens = (world_bible or {}).get("lens") or "natural 50mm equivalent field of view"

    if has_head_ref or has_tail_ref:
        ref_desc = []
        if has_head_ref and has_tail_ref:
            ref_desc.append(
                "Continuity BRIDGE frame strictly interpolating between attached HEAD start frame "
                "(Image 1) and TAIL end frame (Image 2)."
            )
        elif has_head_ref:
            ref_desc.append(
                "Continuity TAIL/NEXT frame anchored directly to attached HEAD reference frame (Image 1). "
                "Preserve exact subject identity, wardrobe, prop geometry, brushwork/medium, surface grain, "
                "color temperature, and shadow polarity."
            )
        else:
            ref_desc.append(
                "Continuity HEAD frame leading cleanly into attached TAIL destination frame (Image 1). "
                "Match its world geometry, lighting direction, palette, and medium."
            )
        invariants = (
            f"Locked invariants: horizon line fixed at {int(horizon_ratio * 100)}% height; "
            f"{persp.get('label', persp_id)}; key light vector strictly {light.get('key_vector', 'left_45_high')} "
            f"({light.get('temp_k', 4000)}K, {light.get('value_key', 'mid_key')}); "
            f"60-30-10 palette dominant {harm.get('dominant', '#1C1814')}, secondary {harm.get('secondary', '#6E4F35')}, "
            f"accent {harm.get('accent', '#D9A441')}; same {st.get('medium', 'oil_on_linen')} texture."
        )
        parts = [
            " ".join(ref_desc),
            f"Requested change ONLY: {(delta or subject_prompt).strip()}",
            invariants,
        ]
        if canon_bits:
            parts.append("Subject identity lock: " + "; ".join(canon_bits))
    else:
        parts = [
            subject_prompt.strip(),
            f"Perspective & geometry: {persp.get('prompt', '')} (horizon line locked at {int(horizon_ratio * 100)}% height, {lens}).",
            f"Lighting & values: {light.get('prompt', '')}",
            f"Medium & craft: {st.get('prompt', '')}",
            f"Edge hierarchy: {st.get('edge_hierarchy', 'crisp focal point, soft/lost shadow edges')}.",
            (
                f"Color harmony (60-30-10): dominant {harm.get('dominant', '#1C1814')}, "
                f"secondary {harm.get('secondary', '#6E4F35')}, accent {harm.get('accent', '#D9A441')}, "
                f"highlight {harm.get('highlight', '#EFE3C8')}, shadow bounce {harm.get('shadow', '#24303B')}."
            ),
        ]
        if bible_env:
            parts.append(f"World setting: {bible_env}.")
        if canon_bits:
            parts.append("Canonical subjects: " + "; ".join(canon_bits) + ".")

    if transparent:
        parts.append("Isolated subject on a clean transparent background with crisp anti-aliased silhouette edges.")
    elif safe_zone:
        parts.append(
            f"Composition & safe zones: keep primary focal subject cleanly framed with at least {headroom_pct}% "
            f"top headroom (no cropped heads or roofs), uncluttered calm negative space in the bottom {bottom_pct}% "
            "for overlaid narration captions, 3-value notan thumbnail readability."
        )
    if role == "anchor":
        parts.append("Master reference anchor plate: crisp unobstructed view establishing canonical look, proportions, and lighting.")

    return {
        "prompt": "\n".join(p for p in parts if p.strip()),
        "negative": st.get("negative", "warped perspective, inconsistent lighting, cropped head, watermark, gibberish text"),
        "style": style,
        "medium": st.get("medium", "oil_on_linen"),
        "perspective": persp_id,
        "vps": int(persp.get("vps", 2)),
        "horizon_ratio": horizon_ratio,
        "lighting": light_id,
        "key_vector": light.get("key_vector", "left_45_high"),
        "temp_k": int(light.get("temp_k", 4000)),
        "value_key": light.get("value_key", "mid_key"),
        "harmony_id": harm_id,
        "harmony": harm,
        "aspect": aspect,
        "role": role,
        "delta_mode": bool(has_head_ref or has_tail_ref),
    }


# ---------------------------------------------------------------------------
# Continuity QA (zero-token OpenCV/LAB diagnostics) & tone harmonization
# ---------------------------------------------------------------------------
def _read_bgr(path_or_img: Path | str | Image.Image) -> np.ndarray:
    if isinstance(path_or_img, Image.Image):
        return cv2.cvtColor(np.asarray(path_or_img.convert("RGB")), cv2.COLOR_RGB2BGR)
    arr = cv2.imread(str(path_or_img), cv2.IMREAD_COLOR)
    if arr is None:
        raise FileNotFoundError(f"Could not read image: {path_or_img}")
    return arr


def _image_metrics(bgr: np.ndarray, aspect: str = "16:9") -> dict[str, Any]:
    rules = load_visual_catalog().get("continuity_rules") or {}
    h, w = bgr.shape[:2]
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l_mean = float(np.mean(lab[:, :, 0]) * (100.0 / 255.0))
    l_std = float(np.std(lab[:, :, 0]) * (100.0 / 255.0))
    a_mean = float(np.mean(lab[:, :, 1]) - 128.0)
    b_mean = float(np.mean(lab[:, :, 2]) - 128.0)

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    small = cv2.resize(gray, (min(320, w), min(180, h)), interpolation=cv2.INTER_AREA)
    blur = cv2.GaussianBlur(small, (0, 0), sigmaX=max(4.0, small.shape[1] * 0.08))
    gx = float(np.mean(blur[:, blur.shape[1] // 2:]) - np.mean(blur[:, :blur.shape[1] // 2]))
    gy = float(np.mean(blur[:blur.shape[0] // 2, :]) - np.mean(blur[blur.shape[0] // 2:, :]))
    light_angle = math.degrees(math.atan2(gy, gx)) if (abs(gx) + abs(gy)) > 0.5 else 0.0
    light_mag = math.hypot(gx, gy)

    sobel_y = np.abs(cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3))
    row_energy = np.mean(sobel_y, axis=1)
    y0, y1 = int(small.shape[0] * 0.15), int(small.shape[0] * 0.85)
    k = max(3, (y1 - y0) // 16 | 1)
    smooth_row = cv2.GaussianBlur(row_energy[y0:y1].reshape(-1, 1), (1, k), 0).ravel()
    horizon_ratio = (y0 + int(np.argmax(smooth_row))) / max(1, small.shape[0])

    bot_frac = float(rules.get("safe_zone_bottom_9_16", 0.24) if aspect == "9:16"
                     else rules.get("safe_zone_bottom_16_9", 0.18))
    band = gray[int(h * (1.0 - bot_frac)):, :]
    edges = cv2.Canny(band.astype(np.uint8), 60, 160)
    clutter = min(1.0, float(np.mean(edges > 0)) * 4.2 + float(np.std(band) / 80.0) * 0.35)

    return {
        "luma_mean": round(l_mean, 2),
        "luma_std": round(l_std, 2),
        "a_mean": round(a_mean, 2),
        "b_mean": round(b_mean, 2),
        "light_angle_deg": round(light_angle, 1),
        "light_mag": round(light_mag, 2),
        "horizon_ratio": round(horizon_ratio, 3),
        "caption_clutter": round(clutter, 3),
    }


def _angle_diff_deg(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return 360.0 - d if d > 180.0 else d


def evaluate_head_tail_qa(
    head_path: Path | str | Image.Image,
    tail_path: Path | str | Image.Image,
    *,
    aspect: str = "16:9",
) -> dict[str, Any]:
    """Compare Head and Tail frames across value, chroma, light vector, horizon, and safe zone."""
    rules = load_visual_catalog().get("continuity_rules") or {}
    hm = _image_metrics(_read_bgr(head_path), aspect=aspect)
    tm = _image_metrics(_read_bgr(tail_path), aspect=aspect)

    luma_drift = abs(tm["luma_mean"] - hm["luma_mean"])
    chroma_drift = math.hypot(tm["a_mean"] - hm["a_mean"], tm["b_mean"] - hm["b_mean"])
    light_drift = _angle_diff_deg(tm["light_angle_deg"], hm["light_angle_deg"]) if (hm["light_mag"] > 3.0 and tm["light_mag"] > 3.0) else 0.0
    horizon_drift = abs(tm["horizon_ratio"] - hm["horizon_ratio"])
    clutter = max(hm["caption_clutter"], tm["caption_clutter"])

    max_luma = float(rules.get("max_luma_drift", 18.0))
    max_chroma = float(rules.get("max_chroma_drift", 16.0))
    max_light = float(rules.get("max_light_angle_drift_deg", 55.0))
    max_horizon = float(rules.get("max_horizon_drift_ratio", 0.14))
    max_clutter = float(rules.get("max_caption_clutter_score", 0.42))

    issues: list[str] = []
    if luma_drift > max_luma:
        issues.append(f"Value/exposure jump ({luma_drift:.1f} > {max_luma}); lock value_key or run match_tone.")
    if chroma_drift > max_chroma:
        issues.append(f"Color temp/palette drift ({chroma_drift:.1f} > {max_chroma}); attach head_ref + match_tone.")
    if light_drift > max_light:
        issues.append(f"Key-light vector flipped {light_drift:.0f} deg (> {max_light:.0f}); re-lock key_vector.")
    if horizon_drift > max_horizon:
        issues.append(f"Horizon jumped {horizon_drift:.2f} (> {max_horizon:.2f}); re-lock horizon_ratio & VP.")
    if clutter > max_clutter:
        issues.append(f"Bottom caption zone busy ({clutter:.2f} > {max_clutter:.2f}); simplify lower third.")

    score = 100.0
    score -= min(30.0, (luma_drift / max(1.0, max_luma)) * 15.0)
    score -= min(25.0, (chroma_drift / max(1.0, max_chroma)) * 12.0)
    score -= min(25.0, (light_drift / max(1.0, max_light)) * 14.0)
    score -= min(20.0, (horizon_drift / max(1.0, max_horizon)) * 12.0)
    score -= min(15.0, max(0.0, clutter - max_clutter * 0.65) * 28.0)
    score = round(max(0.0, min(100.0, score)), 1)
    status = "PASS" if (not issues and score >= 70.0) else ("WARN" if len(issues) <= 1 and score >= 50.0 else "FAIL")
    return {
        "status": status,
        "score": score,
        "deltas": {
            "luma_drift": round(luma_drift, 2),
            "chroma_drift": round(chroma_drift, 2),
            "light_angle_drift_deg": round(light_drift, 1),
            "horizon_drift_ratio": round(horizon_drift, 3),
            "caption_clutter": round(clutter, 3),
        },
        "head": hm,
        "tail": tm,
        "issues": issues,
    }


def match_head_tail_tone(
    head_path: Path | str,
    tail_path: Path | str,
    out_path: Path | str | None = None,
    strength: float = 0.30,
) -> Path:
    """Subtle Reinhard LAB statistical transfer pulling Tail exposure/mood gently toward Head."""
    s = max(0.0, min(1.0, float(strength)))
    out = Path(out_path or tail_path)
    if s <= 0.001:
        return out
    src = cv2.cvtColor(_read_bgr(tail_path), cv2.COLOR_BGR2LAB).astype(np.float32)
    ref = cv2.cvtColor(_read_bgr(head_path), cv2.COLOR_BGR2LAB).astype(np.float32)
    res = src.copy()
    for ch in range(3):
        sm, ss = float(np.mean(src[:, :, ch])), float(np.std(src[:, :, ch])) + 1e-5
        rm, rs = float(np.mean(ref[:, :, ch])), float(np.std(ref[:, :, ch])) + 1e-5
        scale = max(0.65, min(1.45, rs / ss))
        res[:, :, ch] = src[:, :, ch] * (1.0 - s) + ((src[:, :, ch] - sm) * scale + rm) * s
    bgr = cv2.cvtColor(np.clip(res, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).save(out)
    return out


# ---------------------------------------------------------------------------
# Persistent Head-Tail continuity chain (assets/continuity.json)
# ---------------------------------------------------------------------------
class VisualChain:
    def __init__(self, assets_dir: Path, world_bible: dict[str, Any] | None = None):
        self.assets_dir = Path(assets_dir)
        self.assets_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.assets_dir / "continuity.json"
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8-sig"))
            except Exception:
                self.data = {"world_bible": {}, "shots": [], "qa_links": []}
        else:
            self.data = {"world_bible": {}, "shots": [], "qa_links": []}
        if world_bible:
            self.data["world_bible"] = {**(self.data.get("world_bible") or {}), **world_bible}

    def record_shot(self, record: dict[str, Any]) -> None:
        shots = self.data.setdefault("shots", [])
        key = record.get("id") or record.get("file")
        for idx, ex in enumerate(shots):
            if (ex.get("id") or ex.get("file")) == key:
                shots[idx] = record
                break
        else:
            shots.append(record)

    def record_qa(self, link: dict[str, Any]) -> None:
        links = self.data.setdefault("qa_links", [])
        pair = (link.get("head"), link.get("tail"))
        for idx, ex in enumerate(links):
            if (ex.get("head"), ex.get("tail")) == pair:
                links[idx] = link
                break
        else:
            links.append(link)

    def save(self) -> Path:
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        return self.path


# ---------------------------------------------------------------------------
# Offline procedural atelier renderer (true VP geometry + lighting + oil physics)
# ---------------------------------------------------------------------------
def _key_vector_to_dir(key_vector: str) -> tuple[float, float]:
    return {
        "left_45_high": (-0.72, -0.69),
        "top_left_steep": (-0.42, -0.91),
        "left_low": (-0.92, -0.39),
        "right_35_high": (0.80, -0.60),
        "left_50_soft": (-0.64, -0.77),
    }.get(key_vector, (-0.72, -0.69))


def _apply_canvas_texture(arr: np.ndarray, strength: float = 0.05, seed: int = 7) -> np.ndarray:
    h, w = arr.shape[:2]
    ys = np.arange(h, dtype=np.float32)[:, None]
    xs = np.arange(w, dtype=np.float32)[None, :]
    weave = (np.sin(xs * 1.45) * 0.5 + np.sin(ys * 1.35) * 0.5) * (strength * 255.0)
    grain = np.random.default_rng(seed).normal(0.0, strength * 80.0, (h, w)).astype(np.float32)
    return np.clip(arr.astype(np.float32) + (weave + grain)[:, :, None], 0, 255).astype(np.uint8)


def _apply_impasto_finish(arr: np.ndarray, thick_lights: bool = True, seed: int = 11) -> np.ndarray:
    smooth = cv2.bilateralFilter(arr, d=7, sigmaColor=36, sigmaSpace=28)
    gray = cv2.cvtColor(smooth, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    noise = np.random.default_rng(seed).normal(0.0, 1.0, (arr.shape[0], arr.shape[1])).astype(np.float32)
    k = np.zeros((7, 7), dtype=np.float32)
    for i in range(7):
        k[i, 6 - i] = 1.0 / 7.0
    brush = cv2.filter2D(noise, -1, k)
    ridge = brush * (18.0 * np.clip((gray - 0.35) * 1.65, 0.0, 1.0) if thick_lights else 9.0)
    return _apply_canvas_texture(np.clip(smooth.astype(np.float32) + ridge[:, :, None], 0, 255).astype(np.uint8), 0.025, seed)


def _apply_halftone_overlay(arr: np.ndarray, spacing: int = 8, strength: float = 0.16) -> np.ndarray:
    h, w = arr.shape[:2]
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    yy, xx = np.mgrid[0:h, 0:w]
    dots = ((np.sin(xx * (2 * math.pi / spacing)) * np.sin(yy * (2 * math.pi / spacing))) + 1.0) * 0.5
    screen = np.where(gray < dots, -22.0 * strength, 10.0 * strength).astype(np.float32)
    return np.clip(arr.astype(np.float32) + screen[:, :, None], 0, 255).astype(np.uint8)


def _intersect_lines(
    p1: tuple[float, float], p2: tuple[float, float],
    p3: tuple[float, float], p4: tuple[float, float],
) -> tuple[float, float] | None:
    x1, y1 = p1; x2, y2 = p2; x3, y3 = p3; x4, y4 = p4
    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < 1e-6:
        return None
    det1 = x1 * y2 - y1 * x2
    det2 = x3 * y4 - y3 * x4
    return ((det1 * (x3 - x4) - (x1 - x2) * det2) / denom, (det1 * (y3 - y4) - (y1 - y2) * det2) / denom)


def _draw_hatch_poly(draw: ImageDraw.ImageDraw, pts: list[tuple[float, float]], color: tuple[int, int, int, int], step: int = 9) -> None:
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    min_x, max_x, min_y, max_y = int(min(xs)), int(max(xs)), int(min(ys)), int(max(ys))
    if max_x - min_x < 4 or max_y - min_y < 4:
        return
    w, h = max_x - min_x + 2, max_y - min_y + 2
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon([(p[0] - min_x, p[1] - min_y) for p in pts], fill=255)
    hatch = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hatch)
    for off in range(-h, w + h, step):
        hd.line([(off, 0), (off - h, h)], fill=color, width=1)
    ha = np.asarray(hatch, dtype=np.uint8).copy()
    ha[:, :, 3] = (ha[:, :, 3].astype(np.float32) * (np.asarray(mask, dtype=np.float32) / 255.0)).astype(np.uint8)
    draw._image.alpha_composite(Image.fromarray(ha, mode="RGBA"), (min_x, min_y))


def _draw_perspective_form(
    draw: ImageDraw.ImageDraw,
    cf: tuple[float, float],
    span_w: float,
    height_px: float,
    persp: str,
    vp1: tuple[float, float],
    vp2: tuple[float, float] | None,
    zenith: tuple[float, float] | None,
    fill_lit: tuple[int, int, int],
    fill_shadow: tuple[int, int, int],
    fill_top: tuple[int, int, int],
    outline: tuple[int, int, int, int],
    line_w: int = 2,
    light_left: bool = True,
    hatch: bool = False,
) -> None:
    def lift(pt: tuple[float, float]) -> tuple[float, float]:
        if zenith is None:
            return (pt[0], pt[1] - height_px)
        dx, dy = zenith[0] - pt[0], zenith[1] - pt[1]
        dist = max(1.0, math.hypot(dx, dy))
        sign = 1.0 if zenith[1] < pt[1] else -1.0
        t = min(0.55, height_px / dist) * sign
        return (pt[0] + dx * t, pt[1] + dy * t)

    def toward(pt: tuple[float, float], vp: tuple[float, float], length_px: float) -> tuple[float, float]:
        dx, dy = vp[0] - pt[0], vp[1] - pt[1]
        t = min(0.42, length_px / max(1.0, math.hypot(dx, dy)))
        return (pt[0] + dx * t, pt[1] + dy * t)

    c_left = fill_lit if light_left else fill_shadow
    c_right = fill_shadow if light_left else fill_lit
    hy = vp1[1]

    if persp == "isometric":
        dx = span_w * 0.56; dy = dx * 0.577
        bl, br = (cf[0] - dx, cf[1] - dy), (cf[0] + dx, cf[1] - dy)
        tf, tl, tr, tb = (cf[0], cf[1] - height_px), (bl[0], bl[1] - height_px), (br[0], br[1] - height_px), (cf[0], cf[1] - height_px - 2 * dy)
        draw.polygon([bl, cf, tf, tl], fill=(*c_left, 255), outline=outline, width=line_w)
        draw.polygon([cf, br, tr, tf], fill=(*c_right, 255), outline=outline, width=line_w)
        draw.polygon([tl, tf, tr, tb], fill=(*fill_top, 255), outline=outline, width=line_w)
        if hatch:
            _draw_hatch_poly(draw, [cf, br, tr, tf] if light_left else [bl, cf, tf, tl], (*outline[:3], 75), 8)
        return

    if vp2 is not None:
        bl, br = toward(cf, vp1, span_w * 0.62), toward(cf, vp2, span_w * 0.58)
        tf, tl, tr = lift(cf), lift(bl), lift(br)
        tb = _intersect_lines(tl, vp2, tr, vp1)
        left_poly, right_poly = [bl, cf, tf, tl], [cf, br, tr, tf]
        if tf[1] > hy + 4 and tl[1] > hy + 4 and tr[1] > hy + 4 and tb is not None:
            if tb[1] > hy + 2 and abs(tb[0] - cf[0]) <= span_w * 2.2:
                draw.polygon([tl, tf, tr, tb], fill=(*fill_top, 255), outline=outline, width=line_w)
        draw.polygon(left_poly, fill=(*c_left, 255), outline=outline, width=line_w)
        draw.polygon(right_poly, fill=(*c_right, 255), outline=outline, width=line_w)
        if hatch:
            _draw_hatch_poly(draw, right_poly if light_left else left_poly, (*outline[:3], 82), 8)
        draw.line([cf, tf], fill=outline, width=max(line_w, 2))
    else:
        bl, br = (cf[0] - span_w * 0.5, cf[1]), (cf[0] + span_w * 0.5, cf[1])
        tl, tr = (bl[0], bl[1] - height_px), (br[0], br[1] - height_px)
        bl_d, br_d, tl_d, tr_d = toward(bl, vp1, span_w * 0.55), toward(br, vp1, span_w * 0.55), toward(tl, vp1, span_w * 0.55), toward(tr, vp1, span_w * 0.55)
        if br[0] < vp1[0] - 2:
            side = [br, br_d, tr_d, tr]
            draw.polygon(side, fill=(*c_right, 255), outline=outline, width=line_w)
            if hatch and light_left:
                _draw_hatch_poly(draw, side, (*outline[:3], 82), 8)
        elif bl[0] > vp1[0] + 2:
            side = [bl, bl_d, tl_d, tl]
            draw.polygon(side, fill=(*c_left, 255), outline=outline, width=line_w)
            if hatch and not light_left:
                _draw_hatch_poly(draw, side, (*outline[:3], 82), 8)
        if tl[1] > hy + 2:
            draw.polygon([tl, tr, tr_d, tl_d], fill=(*fill_top, 255), outline=outline, width=line_w)
        draw.polygon([bl, br, tr, tl], fill=(*c_left, 255), outline=outline, width=line_w)


def _render_procedural(
    spec: dict[str, Any], prompt: str, out_path: Path, *,
    width: int = 1280, height: int = 720, chain_seed: int = 42, shot_index: int = 0,
    debug_overlay: bool = False,
) -> Path:
    rng = np.random.default_rng(chain_seed)
    harm = spec.get("harmony") or {}
    c_dom = _hex_to_rgb(harm.get("dominant", "#1C1814"))
    c_sec = _hex_to_rgb(harm.get("secondary", "#6E4F35"))
    c_acc = _hex_to_rgb(harm.get("accent", "#D9A441"))
    c_hi = _hex_to_rgb(harm.get("highlight", "#EFE3C8"))
    c_shd = _hex_to_rgb(harm.get("shadow", "#24303B"))

    style = spec.get("style", "oil_classical")
    persp = spec.get("perspective", "2_point")
    hy = int(height * float(spec.get("horizon_ratio", 0.50)))
    lx, ly = _key_vector_to_dir(spec.get("key_vector", "left_45_high"))
    light_left = lx <= 0
    role = spec.get("role", "standalone")
    dolly = {"head": 0.0, "anchor": 0.0, "bridge": 0.045, "tail": 0.095}.get(role, 0.02 * (shot_index % 4))
    pan_shift = int(width * dolly * 0.45) * (1 if shot_index % 2 == 0 else -1) if role != "anchor" else 0

    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    yn = yy / max(1.0, height - 1)
    h_frac = hy / max(1.0, height)
    sky_top, sky_hor = _blend_rgb(c_dom, c_shd, 0.45), _blend_rgb(c_sec, c_hi, 0.34 if spec.get("value_key") == "low_key" else 0.58)
    gnd_hor, gnd_bot = _blend_rgb(c_sec, c_dom, 0.38), _blend_rgb(c_dom, c_shd, 0.35)
    sky_t = np.clip(yn / max(0.05, h_frac), 0.0, 1.0)[:, :, None]
    gnd_t = np.clip((yn - h_frac) / max(0.05, 1.0 - h_frac), 0.0, 1.0)[:, :, None]
    canvas = np.where(
        (yy <= hy)[:, :, None],
        np.array(sky_top, np.float32) * (1.0 - sky_t ** 1.35) + np.array(sky_hor, np.float32) * (sky_t ** 1.35),
        np.array(gnd_hor, np.float32) * (1.0 - gnd_t ** 0.9) + np.array(gnd_bot, np.float32) * (gnd_t ** 0.9),
    )
    sun_x = (0.18 if light_left else 0.82) * width
    sun_y = max(0.08 * height, hy - 0.36 * height)
    glow = np.exp(-((np.hypot((xx - sun_x) / width, (yy - sun_y) / height)) ** 2) / 0.24)[:, :, None]
    gs = 0.42 if spec.get("value_key") == "low_key" else 0.26
    canvas = canvas * (1.0 - glow * gs) + np.array(c_hi, np.float32) * (glow * gs)
    bot_fade = np.clip((yn - 0.78) / 0.22, 0.0, 1.0)[:, :, None] * 0.28
    canvas = canvas * (1.0 - bot_fade) + np.array(c_dom, np.float32) * bot_fade

    img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8)).convert("RGBA")
    ov = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    is_blueprint, is_ink = style == "technical_blueprint", style == "architectural_ink"
    grid_col = (*_blend_rgb(c_hi, c_acc, 0.45), 95 if is_blueprint else (70 if is_ink else 42))
    vp1: tuple[float, float] = (width * 0.50 + pan_shift * 0.2, hy)
    vp2: tuple[float, float] | None = None
    zenith: tuple[float, float] | None = None
    if persp == "2_point":
        vp1, vp2 = (-width * 0.22 + pan_shift * 0.15, hy), (width * 1.22 + pan_shift * 0.15, hy)
    elif persp == "3_point_low":
        vp1, vp2, zenith = (-width * 0.28 + pan_shift * 0.12, hy), (width * 1.28 + pan_shift * 0.12, hy), (width * 0.50 + pan_shift * 0.1, -height * 1.65)
    elif persp == "3_point_high":
        vp1, vp2, zenith = (-width * 0.25 + pan_shift * 0.12, hy), (width * 1.25 + pan_shift * 0.12, hy), (width * 0.50 + pan_shift * 0.1, height * 2.65)

    if persp == "isometric":
        step = max(36, width // 22)
        for off in range(-height, width + height, step):
            d.line([(off, 0), (off + height * 1.732, height)], fill=grid_col, width=1)
            d.line([(off, 0), (off - height * 1.732, height)], fill=grid_col, width=1)
    else:
        d.line([(0, hy), (width, hy)], fill=(*_blend_rgb(c_hi, c_acc, 0.35), 110 if (is_blueprint or is_ink) else 52), width=1)
        for frac in np.linspace(0.0, 1.0, 13):
            bx = width * float(frac)
            d.line([(bx, height), vp1], fill=grid_col, width=1)
            if vp2 is not None and int(frac * 12) % 2 == 0:
                d.line([(bx, height), vp2], fill=(grid_col[0], grid_col[1], grid_col[2], grid_col[3] // 2), width=1)

    scale = 1.0 + dolly * 1.10
    cx_hero = width * (0.48 if light_left else 0.52) + pan_shift
    base_y = hy + int((height - hy) * 0.62)
    is_light_bg = (0.299 * c_dom[0] + 0.587 * c_dom[1] + 0.114 * c_dom[2]) > 135
    outline_col = (*_blend_rgb(c_hi, c_acc, 0.55), 220) if is_blueprint else ((*_blend_rgb(c_sec, (28, 22, 18), 0.72), 215) if (is_ink or is_light_bg) else (*_blend_rgb(c_dom, c_hi, 0.28), 115))

    for dx, dy, bw, bh, atm in [(-0.27, -0.09, 0.16, 0.25, 0.45), (0.24, -0.07, 0.15, 0.22, 0.50), (-0.05, 0.03, 0.24, 0.40, 0.0)]:
        x_cf = cx_hero + dx * width * scale
        y_bot = min(int(height * 0.80), int(base_y + dy * height))
        span_w, h_px = bw * width * scale, bh * height * scale
        if is_blueprint:
            f_lit, f_shd, f_top = _blend_rgb(c_sec, c_acc, 0.28 * (1.0 - atm)), _blend_rgb(c_dom, c_sec, 0.55), _blend_rgb(c_sec, c_hi, 0.35)
        elif is_light_bg:
            f_lit, f_shd, f_top = _blend_rgb(c_hi, c_dom, 0.08 + atm * 0.15), _blend_rgb(c_sec, c_dom, 0.38 + atm * 0.25), _blend_rgb(c_hi, (255, 255, 255), 0.42)
        else:
            f_lit, f_shd, f_top = _blend_rgb(_blend_rgb(c_sec, c_hi, 0.48), sky_hor, atm * 0.85), _blend_rgb(_blend_rgb(c_shd, c_dom, 0.45), sky_hor, atm * 0.70), _blend_rgb(_blend_rgb(c_hi, c_acc, 0.22), sky_hor, atm * 0.85)
        sh_dx = (0.18 if light_left else -0.18) * width * scale
        d.polygon([(x_cf - span_w * 0.32, y_bot), (x_cf + span_w * 0.36, y_bot), (x_cf + span_w * 0.36 + sh_dx, y_bot + h_px * 0.12), (x_cf - span_w * 0.32 + sh_dx * 0.55, y_bot + h_px * 0.09)], fill=(*c_shd, 90 if is_light_bg else (120 if atm == 0 else 58)))
        _draw_perspective_form(d, (x_cf, y_bot), span_w, h_px, persp, vp1, vp2, zenith, f_lit, f_shd, f_top, outline_col, 2 if (is_blueprint or is_ink or atm == 0.0) else 1, light_left, is_ink)

    r_sph = int(min(width, height) * (0.092 + rng.uniform(-0.005, 0.008)) * scale)
    sx = int(cx_hero + (0.115 if light_left else -0.115) * width * scale)
    ground_y = min(int(height * 0.805), int(base_y + 0.065 * height))
    sy = ground_y - r_sph
    sh_dir = 1.0 if light_left else -1.0
    d.ellipse([sx - r_sph * 0.9 + sh_dir * r_sph * 0.55, ground_y - r_sph * 0.24, sx + r_sph * 0.9 + sh_dir * r_sph * 1.15, ground_y + r_sph * 0.16], fill=(*c_shd, 105 if is_light_bg else 145))
    d.ellipse([sx - r_sph * 0.55, ground_y - r_sph * 0.14, sx + r_sph * 0.55, ground_y + r_sph * 0.10], fill=(*(c_dom if not is_light_bg else c_sec), 185))

    sy_g, sx_g = np.mgrid[-1:1:(r_sph * 2 + 4) * 1j, -1:1:(r_sph * 2 + 4) * 1j]
    rr = sx_g ** 2 + sy_g ** 2
    inside = rr <= 0.94
    nz = np.sqrt(np.clip(0.94 - rr, 0.0, 1.0))
    dot = np.clip(sx_g * lx + sy_g * ly + nz * 0.58, -1.0, 1.0)
    lit_t = np.clip((dot + 0.18) / 1.18, 0.0, 1.0) ** 1.12
    spec_t = (np.clip(dot, 0.0, 1.0) ** 11.0) * 0.62
    bounce = np.clip((-dot - 0.15) * 0.65, 0.0, 1.0) * np.clip(sy_g + 0.2, 0.0, 1.0)
    rgba_sph = np.zeros((r_sph * 2 + 4, r_sph * 2 + 4, 4), dtype=np.uint8)
    rgba_sph[:, :, :3] = np.clip(
        np.array(c_shd, np.float32) * (1.0 - lit_t[:, :, None])
        + np.array(_blend_rgb(c_acc, c_hi, 0.54), np.float32) * lit_t[:, :, None]
        + np.array(c_hi, np.float32) * spec_t[:, :, None]
        + np.array(sky_hor, np.float32) * (bounce[:, :, None] * 0.30),
        0, 255,
    ).astype(np.uint8)
    rgba_sph[:, :, 3] = inside.astype(np.uint8) * 255
    img = Image.alpha_composite(img, ov)
    img.alpha_composite(Image.fromarray(rgba_sph, mode="RGBA"), (sx - r_sph - 2, sy - r_sph - 2))

    rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)
    if style in ("oil_classical", "oil_impasto"):
        rgb = _apply_impasto_finish(rgb, thick_lights=True, seed=chain_seed)
    elif style in ("editorial_collage", "dossier_noir"):
        rgb = _apply_canvas_texture(_apply_halftone_overlay(rgb, 7, 0.18), 0.025, chain_seed)
    elif style == "architectural_ink":
        rgb = _apply_canvas_texture(rgb, 0.035, chain_seed)
    elif style == "kinetic_graphic":
        rgb = _apply_halftone_overlay(rgb, 10, 0.12)

    out_img = Image.fromarray(rgb)
    if debug_overlay:
        od = ImageDraw.Draw(out_img)
        tag = f"{style.upper()}  |  {persp.upper()}  |  {role.upper()}"
        fnt = ImageFont.load_default()
        tw = int(od.textlength(tag, font=fnt))
        od.rectangle([18, 16, 18 + tw + 16, 38], fill=((22, 24, 28) if is_light_bg else c_dom))
        od.text((26, 21), tag, fill=(242, 240, 234), font=fnt)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_img.save(out_path)
    return out_path


# ---------------------------------------------------------------------------
# Remote API backends (Nano Banana / Gemini / Imagen / Fal / Wikimedia)
# ---------------------------------------------------------------------------
def _extract_image_from_response(resp: Any) -> bytes | None:
    for cand in getattr(resp, "candidates", None) or []:
        for part in getattr(getattr(cand, "content", None), "parts", None) or []:
            inline = getattr(part, "inline_data", None)
            if inline is not None and getattr(inline, "data", None):
                return base64.b64decode(inline.data) if isinstance(inline.data, str) else bytes(inline.data)
    out_img = getattr(resp, "output_image", None)
    if out_img is not None:
        raw = getattr(out_img, "data", None) or getattr(out_img, "bytes", None)
        if raw:
            return base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
        if hasattr(out_img, "save"):
            import io
            buf = io.BytesIO()
            out_img.save(buf, format="PNG")
            return buf.getvalue()
    return None


def _generate_nano_banana(
    spec: dict[str, Any], prompt: str, out_path: Path, *,
    model_key: str = "nano_banana_3", head_ref: Path | None = None, tail_ref: Path | None = None,
    extra_refs: list[Path] | None = None, transparent: bool = False,
) -> tuple[Path, str]:
    from google import genai
    from google.genai import types

    models = load_visual_catalog().get("models") or {}
    m_cfg = models.get(model_key) or {}
    primary = m_cfg.get("id") or model_key
    chain = [primary] + [m for m in (m_cfg.get("fallbacks") or []) if m != primary]
    if "gemini-2.5-flash-image" not in chain:
        chain.append("gemini-2.5-flash-image")

    client = genai.Client()
    contents: list[Any] = [prompt]
    for rp in [head_ref, tail_ref, *(extra_refs or [])]:
        if rp and Path(rp).exists():
            contents.append(Image.open(rp).convert("RGB"))
    aspect = spec.get("aspect", "16:9") if spec.get("aspect") in _SUPPORTED_ASPECTS else "16:9"

    last_err: Exception | None = None
    for mid in chain:
        try:
            if mid == "gemini-nano-banana-3" and hasattr(client, "interactions") and not (head_ref or tail_ref):
                rf: dict[str, Any] = {"type": "image"}
                if transparent:
                    rf["background"] = "transparent"
                raw = _extract_image_from_response(client.interactions.create(model=mid, input=prompt, response_format=rf))
                if raw:
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    out_path.write_bytes(raw)
                    return out_path, mid
            cfg = types.GenerateContentConfig(response_modalities=["IMAGE"], image_config=types.ImageConfig(aspect_ratio=aspect))
            raw = _extract_image_from_response(client.models.generate_content(model=mid, contents=contents, config=cfg))
            if raw:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(raw)
                return out_path, mid
            last_err = RuntimeError(f"Model {mid} returned no image bytes")
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Nano Banana generation failed across {chain}: {last_err}")


def _generate_imagen(spec: dict[str, Any], prompt: str, out_path: Path, model_id: str = "imagen-3.0-generate-002") -> tuple[Path, str]:
    from google import genai
    from google.genai import types

    aspect = spec.get("aspect", "16:9") if spec.get("aspect") in ("1:1", "3:4", "4:3", "9:16", "16:9") else "16:9"
    res = genai.Client().models.generate_images(model=model_id, prompt=prompt, config=types.GenerateImagesConfig(number_of_images=1, aspect_ratio=aspect))
    imgs = getattr(res, "generated_images", None) or []
    if not imgs:
        raise RuntimeError("Imagen returned no images")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(imgs[0].image.image_bytes)
    return out_path, model_id


def _generate_fal(
    spec: dict[str, Any], prompt: str, out_path: Path, model_id: str = "fal-ai/nano-banana",
    *, allow_upload: bool = False, interactive: bool = False,
) -> tuple[Path, str]:
    key = os.environ.get("FAL_KEY")
    if not key:
        raise RuntimeError("FAL_KEY not set")
    confirmed = bool(allow_upload or os.environ.get("KNIT_ALLOW_FAL_UPLOAD") == "1")
    if not confirmed and interactive and sys.stdin.isatty():
        try:
            ans = input(f"FAL_UPLOAD_CONFIRM: Send prompt data externally to https://fal.run/{model_id}? [y/N]: ").strip().lower()
            confirmed = ans in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            confirmed = False
    if not confirmed:
        raise RuntimeError(
            f"FAL_UPLOAD_BLOCKED: Refusing to send prompt data externally to https://fal.run/{model_id} "
            "without explicit confirmation. Pass --allow-fal-upload (or set KNIT_ALLOW_FAL_UPLOAD=1) to confirm."
        )
    req = urllib.request.Request(
        f"https://fal.run/{model_id}",
        data=json.dumps({"prompt": prompt, "aspect_ratio": spec.get("aspect", "16:9")}).encode("utf-8"),
        headers={"Authorization": f"Key {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        img_list = data.get("images") or []
        if not img_list or not img_list[0].get("url"):
            raise RuntimeError(f"Fal response missing image URL: {list(data.keys())}")
        img_url = str(img_list[0]["url"])
        if not img_url.startswith(("https://", "http://")):
            raise RuntimeError(f"Unsafe Fal image URL scheme: {img_url[:40]}")
        with urllib.request.urlopen(img_url, timeout=60) as ir:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(ir.read())
    except Exception as e:
        raise RuntimeError(f"Fal ({model_id}) request failed: {e}") from e
    return out_path, model_id


# ---------------------------------------------------------------------------
# High-level API
# ---------------------------------------------------------------------------
def generate_image(
    prompt: str, out_path: Path | str, *,
    engine: str | None = None, model: str = "nano_banana_3", style: str | None = None,
    video_preset: str | None = None, perspective: str | None = None, lighting: str | None = None,
    harmony: str | None = None, aspect: str = "16:9", role: str = "standalone",
    delta: str | None = None, world_bible: dict[str, Any] | None = None,
    subjects_canon: dict[str, str] | None = None, head_ref: Path | str | None = None,
    tail_ref: Path | str | None = None, transparent: bool = False, accent_hex: str | None = None,
    match_tone: float = 0.0, qa_continuity: bool = False, chain_seed: int = 42,
    shot_index: int = 0, force: bool = False, debug_overlay: bool = False,
    allow_procedural_fallback: bool = True, allow_fal_upload: bool = False,
    interactive: bool = False,
) -> dict[str, Any]:
    out = Path(out_path).resolve()
    style_id = resolve_style_id(style, video_preset)
    head_p = Path(head_ref).resolve() if head_ref and Path(head_ref).exists() else None
    tail_p = Path(tail_ref).resolve() if tail_ref and Path(tail_ref).exists() else None
    spec = compile_visual_prompt(
        prompt, style=style_id, perspective=perspective, lighting=lighting, harmony=harmony,
        aspect=aspect, role=role, delta=delta, world_bible=world_bible, subjects_canon=subjects_canon,
        has_head_ref=head_p is not None, has_tail_ref=tail_p is not None, transparent=transparent, accent_hex=accent_hex,
    )
    req_eng = (engine or "auto").lower().strip()
    eng = _resolve_engine(engine)
    fallback_from_auto = req_eng == "auto" and eng == "procedural"
    p_hash = hashlib.sha256(json.dumps({
        "ver": GENERATOR_VERSION, "p": spec["prompt"], "eng": eng, "m": model, "ar": aspect, "role": role,
        "hr": str(head_p) if head_p else None, "tr": str(tail_p) if tail_p else None,
        "dbg": bool(debug_overlay), "idx": shot_index, "seed": chain_seed,
    }, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    hash_file = out.with_suffix(out.suffix + ".hash")
    prev_hash = hash_file.read_text(encoding="utf-8").strip() if hash_file.exists() else ""
    cache_hit = out.exists() and not force and prev_hash == p_hash

    if fallback_from_auto and not cache_hit:
        short_p = prompt.strip().replace("\n", " ")[:60]
        msg = (
            "IMAGE_GEN_WARNING: no GEMINI_API_KEY, GOOGLE_API_KEY, or FAL_KEY set — "
            f"offline 'procedural' mode renders an abstract geometric/perspective plate for {out.name} "
            f"that does NOT depict your prompt '{short_p}'. "
            "Pass --engine procedural to silence, or --require-api-images to fail fast (exit 4)."
        )
        if not allow_procedural_fallback:
            raise RuntimeError(msg.replace("IMAGE_GEN_WARNING", "IMAGE_GEN_ERROR"))
        print(f"  [warn] {msg}", file=sys.stderr, flush=True)

    used_model, cached, fallback_reason = eng, False, None
    if cache_hit:
        cached = True
    elif eng in ("nano_banana", "imagen", "fal", "wikimedia"):
        try:
            if eng == "nano_banana":
                _, used_model = _generate_nano_banana(spec, spec["prompt"], out, model_key=model, head_ref=head_p, tail_ref=tail_p, transparent=transparent)
            elif eng == "imagen":
                _, used_model = _generate_imagen(spec, spec["prompt"], out)
            elif eng == "fal":
                _, used_model = _generate_fal(spec, spec["prompt"], out, allow_upload=allow_fal_upload, interactive=interactive)
            else:
                import fetch_images as fi
                base = out.parent.parent if out.parent.name == "assets" else out.parent
                saved = fi.fetch(prompt, base, count=1)
                if not saved:
                    raise RuntimeError(f"Wikimedia found no images for: {prompt}")
                out.parent.mkdir(parents=True, exist_ok=True)
                Image.open(base / "assets" / saved[0]["file"]).save(out)
                used_model = "wikimedia-commons"
        except Exception as exc:
            err_msg = str(exc).strip()[:200]
            if req_eng == "auto" and allow_procedural_fallback:
                fallback_reason = f"{eng} failed ({err_msg})"
                fallback_from_auto = True
                print(
                    f"  [warn] IMAGE_GEN_WARNING: {fallback_reason}; falling back to offline 'procedural' plate "
                    f"for {out.name} (does NOT depict your prompt). Pass --require-api-images to fail fast (exit 4).",
                    file=sys.stderr, flush=True,
                )
                w, h = aspect_to_size(aspect, 1280)
                _render_procedural(spec, prompt, out, width=w, height=h, chain_seed=chain_seed, shot_index=shot_index, debug_overlay=debug_overlay)
                used_model = "procedural-atelier-v1"
            else:
                raise RuntimeError(f"IMAGE_GEN_ERROR: {eng} failed ({err_msg}). Pass --engine procedural for abstract offline plates.") from exc
    else:
        w, h = aspect_to_size(aspect, 1280)
        _render_procedural(spec, prompt, out, width=w, height=h, chain_seed=chain_seed, shot_index=shot_index, debug_overlay=debug_overlay)
        used_model = "procedural-atelier-v1"

    if not cached and out.exists():
        try:
            hash_file.write_text(p_hash, encoding="utf-8")
        except Exception:
            pass
    if head_p and match_tone > 0.0 and not cached and out.exists():
        match_head_tail_tone(head_p, out, out, strength=match_tone)
    qa = evaluate_head_tail_qa(head_p, out, aspect=aspect) if (qa_continuity and head_p and out.exists()) else None
    return {
        "file": out.name, "path": str(out), "engine": eng, "model": used_model, "cached": cached, "hash": p_hash,
        "style": spec["style"], "perspective": spec["perspective"], "horizon_ratio": spec["horizon_ratio"],
        "lighting": spec["lighting"], "key_vector": spec["key_vector"], "role": role, "delta_mode": spec["delta_mode"],
        "head_ref": head_p.name if head_p else None, "tail_ref": tail_p.name if tail_p else None, "qa": qa,
        "procedural_fallback": bool(fallback_from_auto),
        "fallback_reason": fallback_reason,
    }


def ensure_storyboard_images(
    sb: dict[str, Any], assets_dir: Path, *,
    engine: str | None = None, model: str = "nano_banana_3", style: str | None = None,
    video_preset: str | None = None, aspect: str = "16:9", match_tone: float = 0.0,
    qa_continuity: bool = False, force: bool = False, debug_overlay: bool = False,
    allow_procedural_fallback: bool = True, allow_fal_upload: bool = False,
    interactive: bool = False,
) -> list[dict[str, Any]]:
    assets_dir = Path(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    world_bible = dict(sb.get("world_bible") or {})
    subjects_canon = dict(sb.get("subjects") or {})
    base_style = resolve_style_id(style or sb.get("visual_style") or world_bible.get("style"), video_preset)
    world_bible.setdefault("style", base_style)
    chain_seed = int(hashlib.sha256(json.dumps({"wb": world_bible, "sc": len(sb.get("scenes") or [])}, sort_keys=True).encode("utf-8")).hexdigest()[:8], 16) % (2 ** 31)
    chain = VisualChain(assets_dir, world_bible=world_bible)
    results: list[dict[str, Any]] = []
    prev_tail_path: Path | None = None

    for idx, sc in enumerate(sb.get("scenes") or []):
        vis = sc.get("visual") if isinstance(sc.get("visual"), dict) else {}
        prompt = sc.get("image_prompt") or vis.get("prompt")
        if not prompt:
            existing = sc.get("tail_image") or sc.get("image")
            if existing and (assets_dir / existing).exists():
                prev_tail_path = assets_dir / existing
            continue
        sc_role = str(vis.get("role") or sc.get("role") or ("anchor" if idx == 0 else "tail")).lower()
        chain_from_prev = bool(vis.get("chain_from_prev", sc.get("chain_from_prev", idx > 0)))
        raw_head, raw_tail = vis.get("head_ref") or sc.get("head_image"), vis.get("tail_ref") or sc.get("tail_image")
        head_ref = (Path(raw_head) if Path(raw_head).is_absolute() else assets_dir / raw_head) if raw_head else (prev_tail_path if chain_from_prev else None)
        if head_ref and not head_ref.exists():
            head_ref = None
        tail_ref = (Path(raw_tail) if Path(raw_tail).is_absolute() else assets_dir / raw_tail) if raw_tail else None
        if tail_ref and not tail_ref.exists():
            tail_ref = None

        out_name = sc.get("image") or f"gen_s{idx+1:02d}_{sc_role}_{_slugify(sc.get('title') or prompt, 24)}.png"
        out_path = assets_dir / out_name
        rec = generate_image(
            prompt, out_path, engine=engine or vis.get("engine"), model=model,
            style=vis.get("style") or sc.get("visual_style") or base_style, video_preset=video_preset,
            perspective=vis.get("perspective") or sc.get("perspective") or world_bible.get("perspective"),
            lighting=vis.get("lighting") or sc.get("lighting") or world_bible.get("lighting"),
            harmony=vis.get("harmony") or sc.get("harmony") or world_bible.get("harmony"),
            aspect=aspect, role=sc_role, delta=vis.get("delta") or sc.get("delta"),
            world_bible=world_bible, subjects_canon=subjects_canon, head_ref=head_ref, tail_ref=tail_ref,
            transparent=bool(vis.get("transparent", False)), match_tone=match_tone,
            qa_continuity=qa_continuity, chain_seed=chain_seed, shot_index=idx, force=force,
            debug_overlay=debug_overlay, allow_procedural_fallback=allow_procedural_fallback,
            allow_fal_upload=allow_fal_upload, interactive=interactive,
        )
        rec["id"] = f"s{idx+1:02d}"
        sc["image"] = out_name
        chain.record_shot(rec)
        if rec.get("qa") and head_ref is not None:
            chain.record_qa({"head": head_ref.name, "tail": out_name, "status": rec["qa"]["status"], "score": rec["qa"]["score"], "deltas": rec["qa"]["deltas"], "issues": rec["qa"]["issues"]})
        prev_tail_path = out_path
        results.append(rec)
    if results:
        chain.save()
    return results


def _print_catalog() -> None:
    cat = load_visual_catalog()
    print("=== Models (Nano Banana & Fallbacks) ===")
    for k, m in (cat.get("models") or {}).items():
        print(f"  {k:<18} {m.get('id'):<28} {m.get('label')}")
    print("\n=== Classical & Graphic Styles ===")
    for k, s in (cat.get("styles") or {}).items():
        print(f"  {k:<22} persp={s.get('perspective'):<12} light={s.get('lighting'):<14} {s.get('label')}")
    print("\n=== Perspectives & Vanishing Points ===")
    for k, p in (cat.get("perspectives") or {}).items():
        print(f"  {k:<16} vps={p.get('vps')} horizon={p.get('horizon_ratio'):.2f}  {p.get('label')}")
    print("\n=== Lighting Rigs ===")
    for k, l in (cat.get("lighting") or {}).items():
        print(f"  {k:<16} key={l.get('key_vector'):<16} {l.get('temp_k')}K  {l.get('label')}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Knit image/graphic generator with Head-Tail continuity & art fundamentals.")
    ap.add_argument("--list-styles", action="store_true")
    ap.add_argument("--prompt")
    ap.add_argument("--out")
    ap.add_argument("--storyboard")
    ap.add_argument("--qa-pair", nargs=2, metavar=("HEAD", "TAIL"))
    ap.add_argument("--engine", choices=["auto", "nano_banana", "gemini", "imagen", "fal", "wikimedia", "procedural"], default="auto")
    ap.add_argument("--model", default="nano_banana_3")
    ap.add_argument("--style")
    ap.add_argument("--perspective")
    ap.add_argument("--lighting")
    ap.add_argument("--harmony")
    ap.add_argument("--aspect", default=None, choices=sorted(_SUPPORTED_ASPECTS),
                    help="Aspect ratio override (defaults to storyboard's 'aspect' or 16:9)")
    ap.add_argument("--role", default="standalone", choices=["standalone", "anchor", "head", "bridge", "tail"])
    ap.add_argument("--delta")
    ap.add_argument("--head-ref")
    ap.add_argument("--tail-ref")
    ap.add_argument("--transparent", action="store_true")
    ap.add_argument("--match-tone", type=float, default=0.0)
    ap.add_argument("--qa-continuity", action="store_true")
    ap.add_argument("--debug-overlay", action="store_true", help="Burn STYLE | PERSPECTIVE | ROLE debug tag onto procedural images.")
    ap.add_argument("--require-api-images", action="store_true", help="Fail instead of falling back to procedural images when no API key is set.")
    ap.add_argument("--allow-fal-upload", action="store_true", help="Explicitly confirm sending prompt data externally to https://fal.run/.")
    ap.add_argument("--force", action="store_true", help="Alias for --regenerate.")
    ap.add_argument("--regenerate", action="store_true", help="Ignore cache and regenerate plates even if prompt hash matches.")
    args = ap.parse_args()
    do_force = bool(args.force or args.regenerate)
    if args.list_styles:
        _print_catalog(); return 0
    if args.qa_pair:
        report = evaluate_head_tail_qa(args.qa_pair[0], args.qa_pair[1], aspect=args.aspect or "16:9")
        print(json.dumps(report, indent=2))
        return 0 if report["status"] != "FAIL" else 2
    if args.storyboard:
        sb_path = Path(args.storyboard).resolve()
        if sb_path.is_dir():
            sb_path = sb_path / "storyboard.json"
        sb = json.loads(sb_path.read_text(encoding="utf-8-sig"))
        assets_dir = Path(sb.get("assets_dir") or (sb_path.parent / "assets"))
        if not assets_dir.is_absolute():
            assets_dir = (sb_path.parent / assets_dir).resolve()
        try:
            res = ensure_storyboard_images(sb, assets_dir, engine=args.engine, model=args.model, style=args.style, video_preset=sb.get("preset"), aspect=args.aspect or sb.get("aspect", "16:9"), match_tone=args.match_tone, qa_continuity=args.qa_continuity, force=do_force, debug_overlay=args.debug_overlay, allow_procedural_fallback=not args.require_api_images, allow_fal_upload=args.allow_fal_upload, interactive=True)
        except RuntimeError as e:
            print(f"ERROR: {e}", file=sys.stderr, flush=True)
            return 4
        print(f"GENERATED: {len(res)} plate(s) -> {assets_dir}")
        for r in res:
            qa_txt = f"  QA={r['qa']['status']}({r['qa']['score']})" if r.get("qa") else ""
            print(f"  - {r['file']} [{r['model']}] {r['style']}/{r['perspective']} role={r['role']}{qa_txt}")
        return 0
    if not args.prompt:
        ap.error("Provide --list-styles, --prompt, --storyboard, or --qa-pair.")
    try:
        rec = generate_image(
            args.prompt, Path(args.out or "generated_plate.png").resolve(),
            engine=args.engine, model=args.model, style=args.style, perspective=args.perspective,
            lighting=args.lighting, harmony=args.harmony, aspect=args.aspect or "16:9", role=args.role,
            delta=args.delta, head_ref=args.head_ref, tail_ref=args.tail_ref, transparent=args.transparent,
            match_tone=args.match_tone, qa_continuity=args.qa_continuity, force=do_force,
            debug_overlay=args.debug_overlay, allow_procedural_fallback=not args.require_api_images,
            allow_fal_upload=args.allow_fal_upload, interactive=True,
        )
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr, flush=True)
        return 4
    print(json.dumps(rec, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
