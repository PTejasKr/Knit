#!/usr/bin/env python3
"""Zero-dependency stdio MCP server for Knit (JSON-RPC 2.0, MCP protocol 2024-11-05).

Lets Claude Code, Antigravity (AGY), Hermes, Codex, or any MCP client invoke Knit
as native typed tools without constructing shell strings or installing extra packages.

Tools exposed:
  - knit_list_styles        : visual styles, perspectives, lighting rigs, color profiles & font pairs
  - knit_pair_font          : classify, clash-check, synthesize & optionally save dynamic font pairs
  - knit_validate_storyboard: strict preflight validation (schema, media, hooks, English-sub checks)
  - knit_generate_images    : generate storyboard plates with Head-Tail continuity & OpenCV/LAB QA
  - knit_grade_image        : apply filmic Rec.709 color grading to an image
  - knit_render_video       : render storyboard.json to BT.709 MP4 + .srt + qa_sheet.jpg

Run:
  python scripts/mcp_server.py
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
EXTRAS_DIR = SCRIPT_DIR.parent / "extras"
sys.path.insert(0, str(SCRIPT_DIR))

import render_video as rv


def _has_extra(name: str) -> bool:
    return (EXTRAS_DIR / f"{name}.py").is_file()


def _load_extra(name: str):
    return rv._load_extra(name)

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "knit", "version": "1.0.0"}
ALLOWED_ROOT: Path = Path(os.environ.get("KNIT_ALLOWED_ROOT") or Path.cwd()).resolve()


def set_allowed_root(root: str | Path) -> Path:
    global ALLOWED_ROOT
    ALLOWED_ROOT = Path(root).resolve()
    return ALLOWED_ROOT


def _safe_path(raw: str, label: str = "path") -> Path:
    """Restrict all MCP file arguments strictly inside ALLOWED_ROOT (blocks ../ and symlink escapes)."""
    p = Path(raw)
    if not p.is_absolute():
        p = ALLOWED_ROOT / p
    resolved = p.resolve()
    try:
        resolved.relative_to(ALLOWED_ROOT)
    except ValueError as exc:
        raise ValueError(f"Access denied: {label} '{resolved}' is outside allowed project folder '{ALLOWED_ROOT}'. Set KNIT_ALLOWED_ROOT or pass --root.") from exc
    return resolved

TOOLS: list[dict[str, Any]] = [
    {
        "name": "knit_list_styles",
        "description": "List Knit's visual styles, perspectives (1/2/3-pt, isometric), lighting rigs, Nano Banana models, color-science profiles, and built-in/custom font pairs.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "knit_pair_font",
        "description": "Classify an unlisted font, detect pairing contrast clashes, synthesize a complete 7-role font pair + video editing technique, and optionally persist it into modules/fonts.json.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "string", "description": "Font name or combo shorthand (e.g. 'Georgia' or 'Georgia+Calibri')"},
                "name": {"type": "string", "description": "Optional name when saving"},
                "save": {"type": "boolean", "description": "Persist pair to modules/fonts.json custom_pairings", "default": False},
            },
            "required": ["request"],
        },
    },
    {
        "name": "knit_validate_storyboard",
        "description": "Run strict preflight checks on a storyboard.json path (schema, typos, missing media, intro hook quality, English-subtitle default, dynamic fonts).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string", "description": "Path to storyboard.json or its folder"},
                "strict": {"type": "boolean", "default": True},
            },
            "required": ["storyboard_path"],
        },
    },
    {
        "name": "knit_generate_images",
        "description": "Generate storyboard visual plates (Nano Banana / Imagen / Fal / Wikimedia / procedural) with Head-Tail continuity chaining and OpenCV/LAB QA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string"},
                "engine": {"type": "string", "enum": ["auto", "nano_banana", "gemini", "imagen", "fal", "wikimedia", "procedural"], "default": "auto"},
                "model": {"type": "string", "default": "nano_banana_3"},
                "style": {"type": "string"},
                "qa_continuity": {"type": "boolean", "default": True},
                "match_tone": {"type": "number", "default": 0.0},
                "debug_overlay": {"type": "boolean", "default": False},
                "require_api_images": {"type": "boolean", "default": False},
                "allow_fal_upload": {"type": "boolean", "default": False},
                "regenerate": {"type": "boolean", "default": False},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["storyboard_path"],
        },
    },
    {
        "name": "knit_grade_image",
        "description": "Apply a zero-token filmic Rec.709 color-science grading profile to an image file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "profile": {"type": "string", "default": "editorial_noir"},
                "strength": {"type": "number", "default": 1.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "knit_doctor",
        "description": "Check local runtime readiness (ffmpeg/ffprobe, Python deps, Hindi shaping libraqm, HW encoder, offline TTS, and which API keys are configured).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "knit_init_project",
        "description": "Scaffold a starter <directory>/assets/ folder and minimal ready-to-render storyboard.json.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Target project folder path"},
                "preset": {"type": "string", "enum": ["minimal", "funky", "high_impact", "business"], "default": "high_impact"},
                "platform": {"type": "string", "enum": ["youtube", "reel", "tiktok", "x", "web"]},
            },
            "required": ["directory"],
        },
    },
    {
        "name": "knit_render_video",
        "description": "Render storyboard.json into a BT.709 stereo H.264 MP4 + English .srt sidecar + QA contact sheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string"},
                "output_path": {"type": "string"},
                "preset": {"type": "string", "enum": ["minimal", "funky", "high_impact", "business"]},
                "platform": {"type": "string", "enum": ["youtube", "reel", "tiktok", "x", "web"], "default": "youtube"},
                "color_grade": {"type": "string"},
                "narration_lang": {"type": "string"},
                "subtitle_lang": {"type": "string", "enum": ["en", "match"]},
                "image_engine": {"type": "string", "enum": ["auto", "nano_banana", "gemini", "imagen", "fal", "wikimedia", "procedural"]},
                "with_image_gen": {"type": "boolean", "default": False},
                "qa_continuity": {"type": "boolean", "default": False},
                "match_tone": {"type": "number", "default": 0.0},
                "debug_overlay": {"type": "boolean", "default": False},
                "require_api_images": {"type": "boolean", "default": False},
                "allow_fal_upload": {"type": "boolean", "default": False},
                "strict_narration": {"type": "boolean", "default": False},
                "allow_silent_tts": {"type": "boolean", "default": False},
                "allow_placeholders": {"type": "boolean", "default": False},
                "no_placeholders": {"type": "boolean", "default": False},
                "strict": {"type": "boolean", "default": False},
                "lenient": {"type": "boolean", "default": False},
                "validate_only": {"type": "boolean", "default": False},
                "hw": {"type": "boolean", "default": False},
                "no_tts": {"type": "boolean", "default": False},
                "no_sfx": {"type": "boolean", "default": False},
                "tts_engine": {"type": "string", "enum": ["auto", "edge", "offline", "none"], "default": "auto"},
                "preview": {"type": "boolean", "default": False},
                "safe_zones": {"type": "boolean", "default": False},
            },
            "required": ["storyboard_path"],
        },
    },
]


def _active_tools() -> list[dict[str, Any]]:
    """Return core tools always, plus optional extras/ tools only when installed."""
    extra_req = {
        "knit_list_styles": ("generate_images", "color_grade", "font_pairing"),
        "knit_pair_font": ("font_pairing",),
        "knit_generate_images": ("generate_images",),
        "knit_grade_image": ("color_grade",),
    }
    return [t for t in TOOLS if all(_has_extra(m) for m in extra_req.get(t["name"], ()))]


def _resolve_sb(raw: str) -> Path:
    p = _safe_path(raw, "storyboard_path")
    return _safe_path(str(p / "storyboard.json"), "storyboard_path") if p.is_dir() else p


def _validate_storyboard_paths(sb: dict[str, Any], sb_path: Path) -> Path:
    """Confine EVERY path referenced inside storyboard.json strictly inside ALLOWED_ROOT."""
    base_dir = sb_path.parent
    raw_assets = sb.get("assets_dir")
    assets_dir = _safe_path(
        str(raw_assets if (raw_assets and Path(str(raw_assets)).is_absolute()) else (base_dir / (raw_assets or "assets"))),
        "assets_dir",
    )
    for top_k in ("music_track", "audio_ref"):
        val = sb.get(top_k)
        if val:
            vp = Path(str(val))
            _safe_path(str(vp if vp.is_absolute() else base_dir / vp), top_k)

    for idx, sc in enumerate(sb.get("scenes") or [], start=1):
        if not isinstance(sc, dict):
            continue
        vis = sc.get("visual") if isinstance(sc.get("visual"), dict) else {}
        refs: list[tuple[str, str]] = []
        for rk in ("image", "clip", "head_image", "tail_image"):
            if sc.get(rk):
                refs.append((f"scenes[{idx}].{rk}", str(sc[rk])))
        for img_item in (sc.get("images") or []):
            if img_item:
                refs.append((f"scenes[{idx}].images", str(img_item)))
        for rk in ("head_ref", "tail_ref"):
            if vis.get(rk):
                refs.append((f"scenes[{idx}].visual.{rk}", str(vis[rk])))
        for group in ("nodes", "cards"):
            for item in (sc.get(group) or []):
                if isinstance(item, dict) and item.get("image"):
                    refs.append((f"scenes[{idx}].{group}.image", str(item["image"])))
        for label, rval in refs:
            rp = Path(rval)
            _safe_path(str(rp if rp.is_absolute() else assets_dir / rp), label)
    return assets_dir


def _handle_tool(name: str, args: dict[str, Any]) -> tuple[bool, Any]:
    if name == "knit_list_styles":
        gi = _load_extra("generate_images")
        cg = _load_extra("color_grade")
        fp_mod = _load_extra("font_pairing")
        vis = gi.load_visual_catalog()
        col = cg.load_color_catalog()
        return False, {
            "visual_models": list((vis.get("models") or {}).keys()),
            "visual_styles": list((vis.get("styles") or {}).keys()),
            "perspectives": list((vis.get("perspectives") or {}).keys()),
            "lighting": list((vis.get("lighting") or {}).keys()),
            "color_profiles": list((col.get("profiles") or {}).keys()),
            "font_pairs": {k: v.get("_origin", "builtin") for k, v in fp_mod.list_all_pairings().items()},
        }
    if name == "knit_pair_font":
        fp_mod = _load_extra("font_pairing")
        spec = fp_mod.synthesize_font_pair(args["request"], name=args.get("name"), save=bool(args.get("save", False)))
        out = {k: v for k, v in spec.items() if k != "roles"}
        out["verified_loads"] = fp_mod.verify_pair_loads(spec)
        return False, out
    if name == "knit_validate_storyboard":
        sb_path = _resolve_sb(args["storyboard_path"])
        if not sb_path.exists():
            return True, {"error": f"Storyboard not found: {sb_path}"}
        sb = json.loads(sb_path.read_text(encoding="utf-8-sig"))
        assets_dir = _validate_storyboard_paths(sb, sb_path)
        errs, warns = rv.validate_storyboard(sb, assets_dir=assets_dir, strict=bool(args.get("strict", True)), base_dir=sb_path.parent)
        return False, {"valid": not errs, "errors": errs, "warnings": warns}
    if name == "knit_generate_images":
        gi = _load_extra("generate_images")
        sb_path = _resolve_sb(args["storyboard_path"])
        if not sb_path.exists():
            return True, {"error": f"Storyboard not found: {sb_path}"}
        sb = json.loads(sb_path.read_text(encoding="utf-8-sig"))
        assets_dir = _validate_storyboard_paths(sb, sb_path)
        eng = str(args.get("engine", "auto")).lower()
        allow_fal = bool(args.get("allow_fal_upload", False))
        would_use_fal = eng == "fal" or (eng == "auto" and not os.environ.get("GEMINI_API_KEY") and not os.environ.get("GOOGLE_API_KEY") and os.environ.get("FAL_KEY"))
        if would_use_fal and not allow_fal and os.environ.get("KNIT_ALLOW_FAL_UPLOAD") != "1":
            return True, {
                "error": (
                    "FAL_UPLOAD_BLOCKED: Refusing to send prompt data externally to https://fal.run/ "
                    "without explicit consent. Re-call with allow_fal_upload=true (or pass engine='procedural' for offline plates)."
                )
            }
        res = gi.ensure_storyboard_images(
            sb, assets_dir,
            engine=eng, model=args.get("model", "nano_banana_3"),
            style=args.get("style"), video_preset=sb.get("preset"),
            aspect=str(sb.get("aspect", "16:9")), match_tone=float(args.get("match_tone", 0.0)),
            qa_continuity=bool(args.get("qa_continuity", True)),
            force=bool(args.get("force", False) or args.get("regenerate", False)),
            debug_overlay=bool(args.get("debug_overlay", False)),
            allow_procedural_fallback=not bool(args.get("require_api_images", False)),
            allow_fal_upload=allow_fal,
        )
        return False, {"generated": res, "continuity_file": str(assets_dir / "continuity.json")}
    if name == "knit_grade_image":
        cg = _load_extra("color_grade")
        in_p = _safe_path(args["input_path"], "input_path")
        out_p = _safe_path(args["output_path"], "output_path")
        dst = cg.grade_image_file(in_p, out_p, profile=args.get("profile", "editorial_noir"), strength=float(args.get("strength", 1.0)))
        return False, {"output_path": str(dst), "profile": args.get("profile", "editorial_noir")}
    if name == "knit_doctor":
        return False, rv.run_doctor()
    if name == "knit_init_project":
        target = _safe_path(args["directory"], "directory")
        sb_file = rv.init_project(
            target,
            preset_name=str(args.get("preset", "high_impact")),
            platform_name=args.get("platform"),
        )
        return False, {"storyboard_path": str(sb_file), "assets_dir": str(sb_file.parent / "assets")}
    if name == "knit_render_video":
        sb_path = _resolve_sb(args["storyboard_path"])
        if sb_path.exists():
            sb_obj = json.loads(sb_path.read_text(encoding="utf-8-sig"))
            _validate_storyboard_paths(sb_obj, sb_path)
        out_path = _safe_path(args["output_path"], "output_path") if args.get("output_path") else _safe_path(str(sb_path.parent / "output.mp4"), "output_path")
        cmd = [sys.executable, str(SCRIPT_DIR / "render_video.py"), str(sb_path), str(out_path)]
        for flag, key in [
            ("--preset", "preset"), ("--platform", "platform"), ("--color-grade", "color_grade"),
            ("--narration-lang", "narration_lang"), ("--subtitle-lang", "subtitle_lang"),
            ("--image-engine", "image_engine"), ("--tts-engine", "tts_engine"),
        ]:
            if args.get(key):
                cmd.extend([flag, str(args[key])])
        if args.get("match_tone"):
            cmd.extend(["--match-tone", str(args["match_tone"])])
        for flag, key in [
            ("--qa-continuity", "qa_continuity"), ("--preview", "preview"), ("--safe-zones", "safe_zones"),
            ("--debug-overlay", "debug_overlay"), ("--require-api-images", "require_api_images"),
            ("--allow-fal-upload", "allow_fal_upload"),
            ("--strict-narration", "strict_narration"), ("--allow-silent-tts", "allow_silent_tts"),
            ("--allow-placeholders", "allow_placeholders"), ("--no-placeholders", "no_placeholders"),
            ("--strict", "strict"), ("--lenient", "lenient"),
            ("--validate-only", "validate_only"), ("--hw", "hw"),
            ("--no-tts", "no_tts"), ("--no-sfx", "no_sfx"),
            ("--with-image-gen", "with_image_gen"),
        ]:
            if args.get(key):
                cmd.append(flag)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        cache = out_path.parent / ".render_cache"
        return proc.returncode != 0, {
            "exit_code": proc.returncode,
            "output_mp4": str(out_path) if out_path.exists() else None,
            "srt": str(out_path.with_suffix(".srt")) if out_path.with_suffix(".srt").exists() else None,
            "qa_sheet": str(cache / "qa_sheet.jpg") if (cache / "qa_sheet.jpg").exists() else None,
            "poster_png": str(cache / "poster.png") if (cache / "poster.png").exists() else None,
            "timeline_json": str(cache / "timeline.json") if (cache / "timeline.json").exists() else None,
            "stdout_tail": proc.stdout[-1200:],
            "stderr_tail": proc.stderr[-1200:],
        }
    return True, {"error": f"Unknown tool: {name}"}


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    mid = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}
    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": mid,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": _active_tools()}}
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        try:
            is_err, payload = _handle_tool(tname, targs)
        except Exception as e:
            is_err, payload = True, {"error": str(e)}
        return {
            "jsonrpc": "2.0", "id": mid,
            "result": {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "isError": is_err,
            },
        }
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> int:
    ap = argparse.ArgumentParser(description="Zero-dependency stdio MCP server for Knit.")
    ap.add_argument("--root", default=None, help="Allowed project folder root (defaults to KNIT_ALLOWED_ROOT or cwd)")
    args = ap.parse_args()
    if args.root:
        set_allowed_root(args.root)
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError as e:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(e)}}) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
