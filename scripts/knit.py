#!/usr/bin/env python3
"""Knit — lean, broad-command CLI dispatcher.

Usage:
  python scripts/knit.py <command> [args...]

Core commands:
  new <dir> [...]        Scaffold a starter project (assets/ + storyboard.json)
  check <path> [...]     Validate storyboard without rendering
  render <path> [...]    Render storyboard to BT.709 stereo H.264 MP4 + .srt
  doctor                 Check setup (ffmpeg, deps, Hindi shaping, HW, TTS, extras)
  assets ...             Extract images & keyframes from a project folder
  capture ...            Capture live UI screenshots / MP4 / 3D orbit
  voice [status|analyze] Inspect narration/TTS backends & vibe profiles, or analyze a track

Optional extras (manually initiated, never auto-run):
  extras [list]          Show installed optional modules
  extras images ...      AI / procedural image plates & continuity QA
  extras fonts ...       Scan OS fonts, check clashes & save custom pairs
  extras grade ...       Filmic Rec.709 LUT color grading
  extras fetch ...       Wikimedia Commons CC reference images
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
EXTRAS_DIR = SCRIPT_DIR.parent / "extras"

EXTRAS_MAP = {
    "images": ("generate_images.py", "AI / procedural plates & Head-Tail continuity QA"),
    "fonts": ("font_pairing.py", "OS font scanner, clash checker & dynamic pair saver"),
    "grade": ("color_grade.py", "Filmic Rec.709 LUT color grading"),
    "fetch": ("fetch_images.py", "Wikimedia Commons CC reference images"),
}


def _run(script_path: Path, args: list[str]) -> int:
    return subprocess.run([sys.executable, str(script_path), *args]).returncode


def _cmd_voice(args: list[str]) -> int:
    if not args or args[0] in ("status", "list", "--help", "-h"):
        has_edge = bool(importlib.util.find_spec("edge_tts"))
        offline = (
            "Windows SAPI" if sys.platform.startswith("win")
            else ("macOS say" if shutil.which("say")
                  else ("espeak-ng" if shutil.which("espeak-ng")
                        else ("espeak" if shutil.which("espeak") else "unavailable")))
        )
        print("=== Knit Voice ===")
        print(f"  Cloud TTS   : edge-tts ({'installed' if has_edge else 'missing'}) — default online narration")
        print(f"  Offline TTS : {offline} — use '--tts-engine offline' to stay local")
        print("  Subtitles   : English by default ('--subtitle-lang en' | 'match')")
        print("  Vibe modes  : auto, curiosity, investigative, hype, calm")
        print("  Analyze ref : python scripts/knit.py voice analyze <audio_or_video_file>")
        print("  Render flag : python scripts/knit.py render <dir> --tts-engine auto|edge|offline|none")
        return 0
    if args[0] == "analyze":
        if len(args) < 2:
            print("Usage: python scripts/knit.py voice analyze <audio_or_video_file>", file=sys.stderr)
            return 1
        return _run(SCRIPT_DIR / "audio_vibe.py", args[1:])
    print(f"Unknown voice subcommand '{args[0]}'. Use: status | analyze <file>", file=sys.stderr)
    return 1


def _cmd_extras(args: list[str]) -> int:
    if not args or args[0] in ("list", "status", "--help", "-h"):
        print("=== Knit Extras (optional, manual) ===")
        for name, (fname, desc) in EXTRAS_MAP.items():
            ok = (EXTRAS_DIR / fname).is_file()
            state = "installed" if ok else "not installed"
            print(f"  {name:<8} [{state:<13}] {desc}")
        print("\nInstall extras: install.ps1 -WithExtras (Windows) or ./install.sh --with-extras (macOS/Linux)")
        print("Run manually  : python scripts/knit.py extras <images|fonts|grade|fetch> [args...]")
        return 0
    sub = args[0].lower()
    if sub not in EXTRAS_MAP:
        print(f"Unknown extra '{sub}'. Valid: list, {', '.join(EXTRAS_MAP)}", file=sys.stderr)
        return 1
    fname, _ = EXTRAS_MAP[sub]
    target = EXTRAS_DIR / fname
    if not target.is_file():
        print(
            f"Optional extra '{sub}' ({target.name}) is not installed.\n"
            "Re-run install.ps1 -WithExtras (Windows) or ./install.sh --with-extras (macOS/Linux).",
            file=sys.stderr,
        )
        return 1
    return _run(target, args[1:])


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    cmd, rest = args[0].lower(), args[1:]
    if cmd == "new":
        if not rest:
            print("Usage: python scripts/knit.py new <project_dir> [--preset ...] [--platform ...]", file=sys.stderr)
            return 1
        return _run(SCRIPT_DIR / "render_video.py", ["--init", rest[0], *rest[1:]])
    if cmd == "check":
        if not rest:
            print("Usage: python scripts/knit.py check <storyboard_or_dir> [...]", file=sys.stderr)
            return 1
        return _run(SCRIPT_DIR / "render_video.py", [*rest, "--validate-only"])
    if cmd == "render":
        return _run(SCRIPT_DIR / "render_video.py", rest)
    if cmd == "doctor":
        return _run(SCRIPT_DIR / "render_video.py", ["--doctor", *rest])
    if cmd == "assets":
        return _run(SCRIPT_DIR / "extract_assets.py", rest)
    if cmd == "capture":
        return _run(SCRIPT_DIR / "capture_ui.py", rest)
    if cmd == "voice":
        return _cmd_voice(rest)
    if cmd == "extras":
        return _cmd_extras(rest)
    print(f"Unknown command '{cmd}'. Run 'python scripts/knit.py --help' for available commands.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
