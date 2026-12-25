#!/usr/bin/env python3
"""Scan a project or media folder and organize usable assets for Knit.

Usage:
  python extract_assets.py <source_dir> <video_dir> [--max 20] [--min-size 120]

Creates <video_dir>/assets/ with clean copied images (+ keyframes from any short mp4/mov)
and <video_dir>/assets/manifest.json, then prints a compact one-line-per-asset summary
to keep LLM token usage minimal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VID_EXTS = {".mp4", ".mov", ".webm", ".mkv"}
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env",
    "dist", "build", ".next", ".cache", "target", "coverage", ".tmp",
}


def slugify(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip().lower()).strip("_")
    return s[:48] or "asset"


def classify(w: int, h: int, has_alpha: bool, rel_path: str) -> str:
    low = rel_path.lower()
    ratio = w / max(h, 1)
    if any(k in low for k in ("logo", "icon", "brand", "mark", "badge")) or (has_alpha and max(w, h) <= 1024):
        return "logo_cutout"
    if any(k in low for k in ("screen", "shot", "ui", "dash", "app", "page", "demo", "mock")):
        return "ui_screenshot"
    if has_alpha:
        return "subject_cutout"
    if ratio >= 1.35:
        return "hero_landscape"
    if ratio <= 0.85:
        return "portrait_card"
    return "square_card"


def extract_video_frames(vid_path: Path, out_dir: Path, count: int = 3) -> list[Path]:
    """Grab `count` evenly spaced keyframes from a video clip using ffmpeg."""
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        return []
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(vid_path)],
            capture_output=True, text=True, timeout=15,
        )
        dur = float(probe.stdout.strip() or 0)
    except Exception:
        return []
    if dur < 1.0:
        return []

    saved = []
    stem = slugify(vid_path.stem)
    for i in range(count):
        t = dur * (i + 1) / (count + 1)
        out = out_dir / f"{stem}_f{i+1}.jpg"
        r = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(vid_path),
             "-frames:v", "1", "-q:v", "3", str(out)],
            capture_output=True, timeout=20,
        )
        if r.returncode == 0 and out.exists():
            saved.append(out)
    return saved


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract and catalog project assets.")
    ap.add_argument("source_dir", help="Project folder or image folder to scan")
    ap.add_argument("video_dir", help="Destination video project directory")
    ap.add_argument("--max", type=int, default=24, help="Max assets to copy")
    ap.add_argument("--min-size", type=int, default=120, help="Ignore images smaller than this (px)")
    ap.add_argument("--extract-frames", action="store_true", help="Also grab 3 keyframes per mp4/mov")
    args = ap.parse_args()

    src = Path(args.source_dir).resolve()
    vdir = Path(args.video_dir).resolve()
    assets_dir = vdir / "assets"
    audio_dir = vdir / "audio"
    assets_dir.mkdir(parents=True, exist_ok=True)
    audio_dir.mkdir(parents=True, exist_ok=True)

    if not src.exists():
        print(f"ERROR: source_dir not found: {src}", file=sys.stderr)
        return 1

    candidates: list[tuple[int, Path, str, int, int, bool]] = []
    seen_hash: set[str] = set()
    video_files: list[Path] = []

    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        root_p = Path(root)
        # Skip copying from destination assets_dir itself if nested
        if assets_dir == root_p.resolve():
            continue
        for fname in sorted(files):
            fp = root_p / fname
            ext = fp.suffix.lower()
            if ext in VID_EXTS:
                video_files.append(fp)
                continue
            if ext not in IMG_EXTS:
                continue
            try:
                with fp.open("rb") as f:
                    head = f.read(65536)
                digest = hashlib.md5(head + str(fp.stat().st_size).encode()).hexdigest()
                if digest in seen_hash:
                    continue
                with Image.open(fp) as im:
                    w, h = im.size
                    has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
                if max(w, h) < args.min_size or min(w, h) < 48:
                    continue
                seen_hash.add(digest)
                rel = str(fp.relative_to(src))
                score = min(w * h, 1920 * 1080)
                if has_alpha:
                    score += 300_000
                candidates.append((score, fp, rel, w, h, has_alpha))
            except Exception:
                continue

    candidates.sort(key=lambda x: x[0], reverse=True)
    manifest = []
    used_names: set[str] = set()

    for _, fp, rel, w, h, has_alpha in candidates[: args.max]:
        base = slugify(fp.stem)
        ext = fp.suffix.lower()
        name = f"{base}{ext}"
        idx = 2
        while name in used_names:
            name = f"{base}_{idx}{ext}"
            idx += 1
        used_names.add(name)
        dest = assets_dir / name
        if fp.resolve() != dest.resolve():
            shutil.copy2(fp, dest)
        role = classify(w, h, has_alpha, rel)
        manifest.append({
            "file": name, "w": w, "h": h, "alpha": has_alpha,
            "role": role, "from": rel.replace("\\", "/"),
        })

    if args.extract_frames:
        for vf in video_files[:5]:
            for kf in extract_video_frames(vf, assets_dir, count=3):
                if len(manifest) >= args.max + 12:
                    break
                with Image.open(kf) as im:
                    w, h = im.size
                manifest.append({
                    "file": kf.name, "w": w, "h": h, "alpha": False,
                    "role": "video_keyframe", "from": str(vf.relative_to(src)).replace("\\", "/"),
                })

    (assets_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Compact output for low token usage
    print(f"ASSETS_DIR: {assets_dir}")
    print(f"FOUND: {len(manifest)} assets (drop more images into assets/ anytime)")
    for m in manifest:
        tag = "alpha" if m["alpha"] else "opaque"
        print(f"  - {m['file']} ({m['w']}x{m['h']}, {tag}, {m['role']})")
    if not manifest:
        print("  (none found — put screenshots/photos in assets/ or use diagram/scramble/stat scenes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
