#!/usr/bin/env python3
"""Optional zero-API-key CC/public-domain image fetcher for Knit (Wikimedia Commons).

Downloads clean, high-resolution images matching a query directly into <video_dir>/assets/
and logs attribution in assets/credits.json. Prints compact one-line-per-image output
to keep LLM token usage minimal.

Usage:
  python fetch_images.py "<query>" <video_dir> [--count 3] [--min-width 800]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
UA = "KnitVideoSkill/1.0 (https://github.com/PTejasKr/Knit)"


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "img"


def fetch(query: str, out_dir: Path, count: int = 3, min_width: int = 800) -> list[dict]:
    assets = out_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    credits_path = assets / "credits.json"
    credits = []
    if credits_path.exists():
        try:
            loaded = json.loads(credits_path.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, list):
                credits = loaded
        except Exception:
            credits = []

    params = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",  # File: namespace
        "gsrlimit": str(max(count * 4, 12)),
        "gsrsearch": f"{query} filetype:bitmap",
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1600",
    })
    req = urllib.request.Request(f"{API}?{params}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    pages = list((data.get("query") or {}).get("pages", {}).values())
    saved = []
    prefix = slugify(query)
    idx = 1
    for pg in pages:
        if len(saved) >= count:
            break
        info = (pg.get("imageinfo") or [{}])[0]
        mime = info.get("mime", "")
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            continue
        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        if w < min_width or h < 400:
            continue
        url = info.get("thumburl") or info.get("url")
        if not url or not str(url).startswith(("https://", "http://")):
            continue
        ext = ".jpg" if mime == "image/jpeg" else (".png" if mime == "image/png" else ".webp")
        fname = f"web_{prefix}_{idx:02d}{ext}"
        dest = assets / fname
        try:
            ireq = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(ireq, timeout=25) as r:
                raw = r.read()
            if len(raw) < 10_000:
                continue
            dest.write_bytes(raw)
        except Exception:
            continue
        meta = info.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value", "Wikimedia Commons")
        rec = {"file": fname, "w": min(w, 1600), "h": h, "license": lic, "source": info.get("descriptionurl", url)}
        saved.append(rec)
        credits.append(rec)
        idx += 1

    if saved:
        credits_path.write_text(json.dumps(credits, indent=2), encoding="utf-8")
    return saved


def main() -> int:
    ap = argparse.ArgumentParser(description="Fetch free CC/public-domain images from Wikimedia Commons.")
    ap.add_argument("query", help="Search phrase (e.g. 'stealth aircraft f117')")
    ap.add_argument("video_dir", help="Knit video directory")
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--min-width", type=int, default=800)
    args = ap.parse_args()

    try:
        saved = fetch(args.query, Path(args.video_dir).resolve(), args.count, args.min_width)
    except Exception as e:
        print(f"FETCH_ERROR: {e}", file=sys.stderr)
        return 1

    print(f"FETCHED: {len(saved)} image(s) -> {Path(args.video_dir).resolve() / 'assets'}")
    for s in saved:
        print(f"  - {s['file']} ({s['w']}px, {s['license']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
