#!/usr/bin/env python3
"""Capture live web UI screenshots, walkthrough recordings, and 3D WebGL orbits for Knit.

Uses Playwright with your existing Chrome/Edge (or bundled Chromium) — zero extra browser
download needed when Chrome or Edge is installed.

Usage:
  # Screenshots + recorded walkthrough MP4
  python capture_ui.py <url> <video_dir> --record

  # Interactive scripted capture plan (click/fill/hover/scroll/wait/screenshot/orbit)
  python capture_ui.py <url> <video_dir> --plan plan.json --record

  # 3D WebGL / CAD viewer turntable (drags canvas across angles + records clip)
  python capture_ui.py <url> <video_dir> --orbit --record

Plan JSON example (optional):
  [
    {"action": "wait", "ms": 800},
    {"action": "shot", "name": "home.png"},
    {"action": "click", "selector": "text=Get Started"},
    {"action": "wait", "ms": 600},
    {"action": "shot", "name": "workspace.png"},
    {"action": "orbit", "dx": 220, "dy": 0, "steps": 18},
    {"action": "shot", "name": "angle_2.png"}
  ]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def convert_to_mp4(webm_path: Path, mp4_path: Path) -> bool:
    if not shutil.which("ffmpeg"):
        return False
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(webm_path),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-an", "-movflags", "+faststart", str(mp4_path)],
        capture_output=True, text=True,
    )
    if r.returncode == 0 and mp4_path.exists():
        try:
            webm_path.unlink()
        except Exception:
            pass
        return True
    return False


def drag_orbit(page, vw: int, vh: int, dx: float = 240, dy: float = 0, steps: int = 20):
    """Smoothly drag the center of a 3D WebGL/CAD canvas to orbit the camera."""
    cx, cy = vw * 0.5, vh * 0.5
    page.mouse.move(cx, cy)
    page.mouse.down()
    for i in range(1, steps + 1):
        frac = i / steps
        page.mouse.move(cx + dx * frac, cy + dy * frac)
        page.wait_for_timeout(30)
    page.mouse.up()
    page.wait_for_timeout(250)


def launch_browser(pw, headless: bool = True):
    """Try installed Chrome, Edge, then Playwright's bundled Chromium."""
    for ch in ("chrome", "msedge", None):
        try:
            if ch:
                return pw.chromium.launch(channel=ch, headless=headless,
                                          args=["--use-gl=angle", "--ignore-gpu-blocklist"])
            return pw.chromium.launch(headless=headless,
                                      args=["--use-gl=angle", "--ignore-gpu-blocklist"])
        except Exception:
            continue
    raise RuntimeError("No browser found. Install Google Chrome/Edge or run: playwright install chromium")


def main() -> int:
    ap = argparse.ArgumentParser(description="Capture UI screenshots, recordings, and 3D orbits for Knit.")
    ap.add_argument("url", help="URL (http://localhost:PORT, https://..., or file:///...)")
    ap.add_argument("video_dir", help="Knit video directory (outputs go into <video_dir>/assets/)")
    ap.add_argument("--plan", help="Optional JSON action list for clicking/scrolling/orbiting")
    ap.add_argument("--record", action="store_true", help="Record walkthrough video clip (.mp4)")
    ap.add_argument("--orbit", action="store_true", help="Auto-orbit 3D canvas for multi-angle shots")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--wait", type=int, default=1200, help="Initial settle wait (ms)")
    ap.add_argument("--headed", action="store_true", help="Show browser window while capturing")
    args = ap.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(
            "PLAYWRIGHT_MISSING: Install with `pip install playwright` (uses existing Chrome/Edge, no browser download needed). "
            "Or use your active Browser MCP tool to save screenshots directly into <video_dir>/assets/.",
            file=sys.stderr,
        )
        return 2

    vdir = Path(args.video_dir).resolve()
    assets = vdir / "assets"
    rec_tmp = vdir / ".capture_tmp"
    assets.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig")) if args.plan else None

    with sync_playwright() as pw:
        browser = launch_browser(pw, headless=not args.headed)
        ctx_kw = {"viewport": {"width": args.width, "height": args.height}}
        if args.record:
            rec_tmp.mkdir(parents=True, exist_ok=True)
            ctx_kw["record_video_dir"] = str(rec_tmp)
            ctx_kw["record_video_size"] = {"width": args.width, "height": args.height}

        ctx = browser.new_context(**ctx_kw)
        page = ctx.new_page()
        page.goto(args.url, wait_until="networkidle", timeout=45000)
        page.wait_for_timeout(args.wait)

        if plan:
            shot_idx = 1
            for step in plan:
                act = step.get("action", "").lower()
                if act == "wait":
                    page.wait_for_timeout(int(step.get("ms", 600)))
                elif act == "click":
                    page.locator(step["selector"]).first.click(timeout=10000)
                elif act == "fill":
                    page.locator(step["selector"]).first.fill(step.get("value", ""), timeout=10000)
                elif act == "hover":
                    page.locator(step["selector"]).first.hover(timeout=10000)
                elif act == "scroll":
                    page.mouse.wheel(0, int(step.get("dy", 500)))
                    page.wait_for_timeout(350)
                elif act == "orbit":
                    drag_orbit(page, args.width, args.height,
                               dx=float(step.get("dx", 240)),
                               dy=float(step.get("dy", 0)),
                               steps=int(step.get("steps", 20)))
                elif act == "shot":
                    name = step.get("name") or f"ui_{shot_idx:02d}.png"
                    if not name.endswith((".png", ".jpg")):
                        name += ".png"
                    page.screenshot(path=str(assets / name))
                    saved.append(name)
                    shot_idx += 1
        elif args.orbit:
            # 4-angle 3D turntable capture
            angles = [
                ("3d_hero.png", 0, 0),
                ("3d_quarter.png", 210, -25),
                ("3d_side.png", 240, 20),
                ("3d_detail.png", -160, -70),
            ]
            for name, dx, dy in angles:
                if dx or dy:
                    drag_orbit(page, args.width, args.height, dx=dx, dy=dy, steps=24)
                page.screenshot(path=str(assets / name))
                saved.append(name)
        else:
            # Default: hero + scrolled mid + lower view
            page.screenshot(path=str(assets / "ui_hero.png"))
            saved.append("ui_hero.png")
            total_h = page.evaluate("() => document.body.scrollHeight") or 0
            if total_h > args.height * 1.2:
                page.evaluate("() => window.scrollTo({top: document.body.scrollHeight * 0.45, behavior: 'smooth'})")
                page.wait_for_timeout(700)
                page.screenshot(path=str(assets / "ui_mid.png"))
                saved.append("ui_mid.png")
                page.evaluate("() => window.scrollTo({top: document.body.scrollHeight * 0.85, behavior: 'smooth'})")
                page.wait_for_timeout(700)
                page.screenshot(path=str(assets / "ui_bottom.png"))
                saved.append("ui_bottom.png")

        vid_obj = page.video
        ctx.close()
        browser.close()

        if args.record and vid_obj is not None:
            raw = Path(vid_obj.path())
            out_name = "3d_turntable.mp4" if args.orbit else "ui_walkthrough.mp4"
            out_mp4 = assets / out_name
            if convert_to_mp4(raw, out_mp4):
                saved.append(out_name)
            else:
                fallback = assets / raw.name
                shutil.move(str(raw), str(fallback))
                saved.append(fallback.name)
            shutil.rmtree(rec_tmp, ignore_errors=True)

    print(f"CAPTURED: {len(saved)} file(s) -> {assets}")
    for s in saved:
        print(f"  - {s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
