#!/usr/bin/env python3
"""Knit dynamic font pairing, classification & on-the-fly learner module.

Reads addressable rules from modules/fonts.json, scans bundled fonts + installed OS
fonts, classifies unlisted user-requested fonts, detects contrast/clash conflicts,
synthesizes complete 7-role font pairs + video editing technique profiles on the fly,
and optionally saves newly learned pairs into modules/fonts.json (custom_pairings).

Usage:
  python font_pairing.py --list
  python font_pairing.py --classify "Georgia"
  python font_pairing.py --pair "Georgia+Segoe UI" --name "my_editorial" [--save] [--verify]
  python font_pairing.py --scan-local
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import ImageFont

SKILL_DIR = Path(__file__).resolve().parent.parent
FONTS_DIR = SKILL_DIR / "fonts"
MODULES_DIR = SKILL_DIR / "modules"
FONTS_JSON = MODULES_DIR / "fonts.json"

ALL_ROLES = ("impact", "display", "body", "regular", "serif", "gothic", "mono")
_FONT_EXTS = {".ttf", ".otf", ".ttc"}


# ---------------------------------------------------------------------------
# Catalog IO
# ---------------------------------------------------------------------------
def load_font_module() -> dict[str, Any]:
    if FONTS_JSON.exists():
        try:
            return json.loads(FONTS_JSON.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return {
        "editing_techniques": {},
        "pairings": {},
        "font_taxonomy": {},
        "pairing_rules": {},
        "custom_pairings": {},
    }


def save_custom_pairing(name: str, spec: dict[str, Any]) -> Path:
    """Persist a learned/synthesized font pair into modules/fonts.json under custom_pairings."""
    data = load_font_module()
    key = _norm_key(name)
    data.setdefault("custom_pairings", {})[key] = {
        "label": spec.get("label", key.replace("_", " ").title()),
        "principle": spec.get("principle", ""),
        "technique": spec.get("technique", "editorial_authority"),
        "source_request": spec.get("source_request", name),
        "roles": spec.get("roles", {}),
        "warnings": spec.get("warnings", []),
    }
    FONTS_JSON.parent.mkdir(parents=True, exist_ok=True)
    FONTS_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return FONTS_JSON


def _norm_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").strip().lower()).strip("_") or "custom_pair"


def _norm_match(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


# ---------------------------------------------------------------------------
# Local font index (bundled SIL-OFL + installed OS fonts)
# ---------------------------------------------------------------------------
def _system_font_dirs() -> list[Path]:
    dirs = [FONTS_DIR]
    if sys.platform.startswith("win"):
        win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        local_fonts = Path.home() / "AppData" / "Local" / "Microsoft" / "Windows" / "Fonts"
        dirs.extend([win_fonts, local_fonts])
    elif sys.platform == "darwin":
        dirs.extend([
            Path("/System/Library/Fonts"),
            Path("/Library/Fonts"),
            Path.home() / "Library" / "Fonts",
        ])
    else:
        dirs.extend([
            Path("/usr/share/fonts"),
            Path("/usr/local/share/fonts"),
            Path.home() / ".fonts",
            Path.home() / ".local" / "share" / "fonts",
        ])
    return [d for d in dirs if d.exists()]


@lru_cache(maxsize=1)
def index_local_fonts() -> list[dict[str, str]]:
    """Index bundled + installed OS font files with (path, stem, family, style, source)."""
    found: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    for base in _system_font_dirs():
        is_bundled = base.resolve() == FONTS_DIR.resolve()
        # Walk system font trees (depth-friendly); bundled dir is flat
        walker = [base] if is_bundled else [r for r, _, _ in os.walk(base)]
        for root in walker:
            rp = Path(root)
            try:
                entries = sorted(rp.iterdir())
            except OSError:
                continue
            for fp in entries:
                if not fp.is_file() or fp.suffix.lower() not in _FONT_EXTS:
                    continue
                key = str(fp.resolve()).lower()
                if key in seen_paths:
                    continue
                seen_paths.add(key)
                family = fp.stem
                style = ""
                try:
                    # One-line Pillow metadata lookup (zero binary font-table boilerplate)
                    nm = ImageFont.truetype(str(fp), 16).getname()
                    if nm and nm[0]:
                        family, style = str(nm[0]), str(nm[1] or "")
                except Exception:
                    pass
                found.append({
                    "path": str(fp.resolve()),
                    "file": fp.name,
                    "stem": fp.stem,
                    "family": family,
                    "style": style,
                    "source": "bundled" if is_bundled else "system",
                })
    return found


def find_font_file(query: str, prefer_bold: bool = True) -> dict[str, str] | None:
    """Locate a bundled or OS-installed font file matching a name, family, or direct path."""
    if not query:
        return None
    q_path = Path(query)
    if q_path.exists() and q_path.is_file() and q_path.suffix.lower() in _FONT_EXTS:
        return {"path": str(q_path.resolve()), "file": q_path.name, "stem": q_path.stem,
                "family": q_path.stem, "style": "", "source": "explicit"}
    # Exact match inside bundled fonts/ folder
    if (FONTS_DIR / query).exists():
        p = (FONTS_DIR / query).resolve()
        return {"path": str(p), "file": p.name, "stem": p.stem,
                "family": p.stem, "style": "", "source": "bundled"}

    qn = _norm_match(query)
    if not qn:
        return None
    idx = index_local_fonts()

    def _score(rec: dict[str, str]) -> float:
        fn = _norm_match(rec["family"])
        sn = _norm_match(rec["stem"])
        full = _norm_match(f"{rec['family']} {rec['style']}")
        s = 0.0
        if qn in (fn, sn, full, _norm_match(rec["file"])):
            s = 100.0
        elif fn.startswith(qn) or sn.startswith(qn):
            s = 82.0 - min(20.0, abs(len(fn) - len(qn)) * 0.8)
        elif qn in fn or qn in sn or qn in full:
            s = 66.0 - min(18.0, abs(len(fn) - len(qn)) * 0.5)
        else:
            r = max(difflib.SequenceMatcher(None, qn, fn).ratio(),
                    difflib.SequenceMatcher(None, qn, sn).ratio())
            if r < 0.72:
                return 0.0
            s = r * 55.0
        # Slight preference for bundled fonts & requested bold weight
        if rec["source"] == "bundled":
            s += 4.0
        st_low = (rec["style"] + " " + rec["stem"]).lower()
        is_bold = any(k in st_low for k in ("bold", "heavy", "black", "extrabold", "bd"))
        is_italic = "italic" in st_low or "oblique" in st_low
        if prefer_bold and is_bold and not is_italic:
            s += 3.5
        elif not prefer_bold and ("regular" in st_low or not (is_bold or is_italic)):
            s += 3.0
        if is_italic and "italic" not in query.lower():
            s -= 3.5
        return s

    best: dict[str, str] | None = None
    best_s = 0.0
    for rec in idx:
        sc = _score(rec)
        if sc > best_s:
            best_s = sc
            best = rec
    return best if best_s >= 42.0 else None


# ---------------------------------------------------------------------------
# Font taxonomy classification & contrast conflict checking
# ---------------------------------------------------------------------------
def classify_font(font_name: str, file_rec: dict[str, str] | None = None) -> dict[str, Any]:
    """Classify any known or unlisted typeface into a Knit typography voice."""
    cat = load_font_module()
    taxonomy = cat.get("font_taxonomy") or {}
    probe = " ".join([
        str(font_name or ""),
        (file_rec or {}).get("family", ""),
        (file_rec or {}).get("stem", ""),
    ]).lower().strip()
    probe_norm = _norm_match(probe)

    best_cls = "humanist_grotesk"
    best_hits = 0
    matched_by = "fallback_neutral"

    # Order favors specific classifications before broad humanist_sans fallback
    order = (
        "blackletter", "mono", "script_display", "condensed_impact",
        "slab_serif", "serif_editorial", "expressive_display",
        "geometric_sans", "humanist_grotesk",
    )
    for cid in order:
        spec = taxonomy.get(cid) or {}
        for fam in spec.get("families") or []:
            if _norm_match(fam) and _norm_match(fam) in probe_norm:
                return {
                    "class_id": cid,
                    "label": spec.get("label", cid),
                    "primary_role": spec.get("primary_role", "display"),
                    "confidence": "high",
                    "matched_by": f"family:{fam}",
                }
    for cid in order:
        spec = taxonomy.get(cid) or {}
        hits = sum(1 for pat in (spec.get("patterns") or []) if re.search(pat, probe))
        if hits > best_hits:
            best_hits = hits
            best_cls = cid
            matched_by = "pattern"

    spec = taxonomy.get(best_cls) or {}
    return {
        "class_id": best_cls,
        "label": spec.get("label", best_cls),
        "primary_role": spec.get("primary_role", "display"),
        "confidence": "medium" if best_hits > 0 else "low",
        "matched_by": matched_by,
    }


def check_pair_harmony(primary_cls: str, secondary_cls: str) -> tuple[bool, str]:
    """Check whether two classifications harmonize or clash under editorial pairing rules."""
    rules = (load_font_module().get("pairing_rules") or {}).get(primary_cls) or {}
    clashes = set(rules.get("clash_with") or [])
    harmonies = set(rules.get("harmony_with") or [])
    if secondary_cls in clashes:
        return (
            False,
            f"Contrast warning: '{primary_cls}' + '{secondary_cls}' often compete visually; "
            f"consider pairing '{primary_cls}' with 'humanist_grotesk' (Inter) or 'mono'.",
        )
    if secondary_cls in harmonies:
        return True, f"Strong pairing contrast: '{primary_cls}' + '{secondary_cls}'."
    return True, f"Neutral pairing: '{primary_cls}' + '{secondary_cls}' (use size/weight contrast)."


# ---------------------------------------------------------------------------
# Dynamic font-pair synthesizer & resolver
# ---------------------------------------------------------------------------
def _to_role_entry(file_rec: dict[str, str], axes: list[float] | None = None) -> list[Any]:
    # Bundled fonts use compact relative filenames; OS fonts store full path
    ref = file_rec["file"] if file_rec.get("source") == "bundled" else file_rec["path"]
    return [ref, axes]


def _copy_roles(roles: dict[str, list[list[Any]]]) -> dict[str, list[list[Any]]]:
    return {k: [list(item) for item in v] for k, v in roles.items()}


def list_all_pairings() -> dict[str, dict[str, Any]]:
    data = load_font_module()
    out: dict[str, dict[str, Any]] = {}
    for k, v in (data.get("pairings") or {}).items():
        out[k] = {**v, "_origin": "builtin"}
    for k, v in (data.get("custom_pairings") or {}).items():
        out[k] = {**v, "_origin": "custom"}
    return out


def synthesize_font_pair(
    request: str | dict[str, Any],
    *,
    name: str | None = None,
    primary_role: str | None = None,
    save: bool = False,
) -> dict[str, Any]:
    """Build a complete 7-role font pair + editing technique around any unlisted font(s)."""
    data = load_font_module()
    builtins = data.get("pairings") or {}
    rules_map = data.get("pairing_rules") or {}
    techs = data.get("editing_techniques") or {}

    explicit_roles: dict[str, str] = {}
    req_label = ""
    if isinstance(request, dict):
        req_label = str(request.get("name") or request.get("display") or request.get("primary") or "custom")
        save = save or bool(request.get("save") or request.get("save_pair"))
        if request.get("primary"):
            explicit_roles["_primary"] = str(request["primary"])
        for role in ALL_ROLES:
            if request.get(role):
                explicit_roles[role] = str(request[role])
        if request.get("base_pair") and request["base_pair"] in builtins:
            base_id = str(request["base_pair"])
        else:
            base_id = ""
    else:
        raw = str(request or "").strip()
        req_label = raw
        base_id = ""
        # Support "Display+Body" or "Display / Body / Mono" shorthand!
        parts = [p.strip() for p in re.split(r"[+/|]", raw) if p.strip()]
        if len(parts) == 1:
            explicit_roles["_primary"] = parts[0]
        elif len(parts) == 2:
            explicit_roles["display"] = parts[0]
            explicit_roles["body"] = parts[1]
        elif len(parts) >= 3:
            explicit_roles["display"] = parts[0]
            explicit_roles["body"] = parts[1]
            explicit_roles["mono"] = parts[2]

    warnings: list[str] = []
    resolved_files: dict[str, dict[str, str]] = {}
    classes: dict[str, dict[str, Any]] = {}

    # Resolve primary shorthand first so we know its natural role & base pair
    if "_primary" in explicit_roles:
        q = explicit_roles.pop("_primary")
        rec = find_font_file(q, prefer_bold=True)
        if rec:
            cls = classify_font(q, rec)
            target_role = primary_role or cls["primary_role"]
            explicit_roles[target_role] = q
            resolved_files[target_role] = rec
            classes[target_role] = cls
        else:
            warnings.append(f"Font '{q}' was not found in bundled or OS fonts; falling back to closest curated pair.")
            cls = classify_font(q, None)
            classes["_fallback"] = cls

    # Resolve every explicit role font
    for role, q in list(explicit_roles.items()):
        if role not in ALL_ROLES:
            continue
        if role not in resolved_files:
            prefer_bold = role != "regular"
            rec = find_font_file(q, prefer_bold=prefer_bold)
            if rec:
                resolved_files[role] = rec
                classes[role] = classify_font(q, rec)
            else:
                warnings.append(f"Font '{q}' for role '{role}' not found locally; using base-pair fallback.")

    # Choose best base pair & editing technique from primary voice
    lead_cls = (
        classes.get("display")
        or classes.get("impact")
        or classes.get("body")
        or classes.get("mono")
        or next(iter(classes.values()), {"class_id": "humanist_grotesk", "label": "Neutral Sans"})
    )
    rule = rules_map.get(lead_cls["class_id"]) or rules_map.get("humanist_grotesk") or {}
    if not base_id:
        base_id = rule.get("base_pair", "swiss")
    base_pair = builtins.get(base_id) or builtins.get("swiss") or {}
    roles = _copy_roles(base_pair.get("roles") or {})
    technique_id = rule.get("technique") or base_pair.get("technique", "editorial_authority")

    # Apply resolved user fonts onto requested (and sensible companion) roles
    for role, rec in resolved_files.items():
        # Prepend user font ahead of base-pair fallback
        existing = roles.get(role, [])
        roles[role] = [_to_role_entry(rec, None)] + existing
        # If user asked for a single body font, keep regular coherent with it!
        if role == "body" and "regular" not in resolved_files:
            reg_rec = find_font_file(rec["family"], prefer_bold=False) or rec
            roles["regular"] = [_to_role_entry(reg_rec, None)] + roles.get("regular", [])
        # If user asked for a display serif and didn't specify serif slot, sync it
        if role == "display" and classes.get("display", {}).get("class_id") in ("serif_editorial", "slab_serif") and "serif" not in resolved_files:
            roles["serif"] = [_to_role_entry(rec, None)] + roles.get("serif", [])

    # Check harmony when both display and body (or impact and body) were explicitly chosen
    if "display" in classes and "body" in classes:
        ok, msg = check_pair_harmony(classes["display"]["class_id"], classes["body"]["class_id"])
        if not ok:
            warnings.append(msg)
    elif "impact" in classes and "body" in classes:
        ok, msg = check_pair_harmony(classes["impact"]["class_id"], classes["body"]["class_id"])
        if not ok:
            warnings.append(msg)

    pair_name = _norm_key(name or (request.get("name") if isinstance(request, dict) else None) or req_label)
    spec = {
        "name": pair_name,
        "label": f"Custom: {req_label}",
        "_origin": "synthesized" if resolved_files else "fallback",
        "base_pair": base_id,
        "primary_class": lead_cls["class_id"],
        "principle": rule.get("rationale", f"Synthesized around '{req_label}' using {base_id} harmony rules."),
        "technique": technique_id,
        "editing": techs.get(technique_id, {}),
        "roles": roles,
        "resolved_roles": {r: f"{rec['family']} ({rec['source']})" for r, rec in resolved_files.items()},
        "matched_any": bool(resolved_files),
        "warnings": warnings,
        "source_request": req_label,
    }
    if save and resolved_files:
        save_custom_pairing(pair_name, spec)
        spec["_origin"] = "custom_saved"
    return spec


def resolve_font_pair(
    font_pair_cfg: str | dict[str, Any] | None,
    *,
    preset_default: str = "swiss",
    role_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Master resolver called by render_video.py for built-in, custom, unlisted, or dict specs."""
    data = load_font_module()
    techs = data.get("editing_techniques") or {}
    all_pairs = list_all_pairings()

    if isinstance(font_pair_cfg, dict):
        return synthesize_font_pair(font_pair_cfg)

    key = str(font_pair_cfg or preset_default or "swiss").strip()
    low = key.lower()
    if low in all_pairs and not role_overrides:
        p = all_pairs[low]
        tid = p.get("technique", "editorial_authority")
        return {
            "name": low,
            "label": p.get("label", low),
            "_origin": p.get("_origin", "builtin"),
            "base_pair": low,
            "principle": p.get("principle", ""),
            "technique": tid,
            "editing": techs.get(tid, {}),
            "roles": _copy_roles(p.get("roles") or {}),
            "resolved_roles": {},
            "matched_any": True,
            "warnings": [],
        }

    # Merge explicit per-role overrides (`"fonts": {"display": "Georgia"}`) with base pair
    if role_overrides and isinstance(role_overrides, dict):
        merged = dict(role_overrides)
        if low in all_pairs:
            merged.setdefault("base_pair", low)
        return synthesize_font_pair(merged, name=f"{_norm_key(low)}_custom")

    # Unknown font string -> synthesize dynamically on the fly!
    return synthesize_font_pair(key)


def verify_pair_loads(spec: dict[str, Any], size: int = 32) -> dict[str, str]:
    """Check that every role in a synthesized pair actually loads via Pillow."""
    out: dict[str, str] = {}
    for role in ALL_ROLES:
        entries = (spec.get("roles") or {}).get(role) or []
        loaded = "MISSING"
        for ref, axes in entries:
            p = Path(ref)
            if not p.is_absolute():
                p = FONTS_DIR / ref
            if p.exists():
                try:
                    f = ImageFont.truetype(str(p), size)
                    if axes:
                        try:
                            f.set_variation_by_axes(axes)
                        except Exception:
                            pass
                    nm = f.getname()
                    loaded = f"{nm[0]} ({p.name})"
                    break
                except Exception:
                    continue
        out[role] = loaded
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Knit dynamic font pairing & typography learner.")
    ap.add_argument("--list", action="store_true", help="List built-in and saved custom font pairs.")
    ap.add_argument("--classify", help="Classify any known or unlisted font and locate it locally.")
    ap.add_argument("--pair", help="Synthesize a font pair on the fly (e.g. 'Georgia' or 'Oswald+Inter').")
    ap.add_argument("--role", choices=ALL_ROLES, help="Preferred role for single-font --pair.")
    ap.add_argument("--name", help="Name for the synthesized/saved pair.")
    ap.add_argument("--save", action="store_true", help="Persist synthesized pair into modules/fonts.json.")
    ap.add_argument("--verify", action="store_true", help="Verify Pillow loads every role in the pair.")
    ap.add_argument("--scan-local", action="store_true", help="Summarize bundled & OS-installed font families.")
    args = ap.parse_args()

    if args.list:
        pairs = list_all_pairings()
        print(f"=== Knit Font Pairs ({len(pairs)}) ===")
        for k, v in pairs.items():
            tag = "[custom]" if v.get("_origin") == "custom" else "[builtin]"
            disp = ((v.get("roles") or {}).get("display") or [["?"]])[0][0]
            body = ((v.get("roles") or {}).get("body") or [["?"]])[0][0]
            print(f"  {k:<16} {tag:<9} tech={v.get('technique', '?'):<20} display={disp}  body={body}")
        return 0

    if args.scan_local:
        idx = index_local_fonts()
        bundled = [r for r in idx if r["source"] == "bundled"]
        system = [r for r in idx if r["source"] == "system"]
        print(f"Bundled fonts: {len(bundled)} | System fonts: {len(system)}")
        fams = sorted({r["family"] for r in system})
        print(f"Unique system families ({len(fams)}): " + ", ".join(fams[:40]) + ("..." if len(fams) > 40 else ""))
        return 0

    if args.classify:
        rec = find_font_file(args.classify)
        cls = classify_font(args.classify, rec)
        rule = (load_font_module().get("pairing_rules") or {}).get(cls["class_id"], {})
        print(json.dumps({
            "query": args.classify,
            "found": rec,
            "classification": cls,
            "recommended_base_pair": rule.get("base_pair"),
            "recommended_technique": rule.get("technique"),
            "rationale": rule.get("rationale"),
            "harmony_with": rule.get("harmony_with"),
            "clash_with": rule.get("clash_with"),
        }, indent=2))
        return 0

    if args.pair:
        spec = synthesize_font_pair(args.pair, name=args.name, primary_role=args.role, save=args.save)
        summary = {k: v for k, v in spec.items() if k != "roles"}
        if args.verify:
            summary["verified_loads"] = verify_pair_loads(spec)
        print(json.dumps(summary, indent=2))
        return 0

    ap.error("Provide --list, --classify, --pair, or --scan-local.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
