#!/usr/bin/env bash
# Install Knit into Claude Code, Antigravity (AGY), Hermes, Codex, and ~/.agents skills folders.
# Preserves user-learned custom_pairings in modules/fonts.json across upgrades and checks runtime deps.
#
# Usage:
#   chmod +x install.sh && ./install.sh [--install-deps] [--with-extras]
set -euo pipefail

INSTALL_DEPS=0
WITH_EXTRAS=0
for ARG in "$@"; do
  case "$ARG" in
    --install-deps) INSTALL_DEPS=1 ;;
    --with-extras) WITH_EXTRAS=1 ;;
  esac
done

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY_BIN="$(command -v python3 || command -v python || true)"

for DEST in \
  "$HOME/.claude/skills/knit" \
  "$HOME/.gemini/config/skills/knit" \
  "$HOME/.hermes/skills/knit" \
  "$HOME/.codex/skills/knit" \
  "$HOME/.agents/skills/knit"
do
  mkdir -p "$(dirname "$DEST")"
  SAVED_FONTS=""
  if [ -f "$DEST/modules/fonts.json" ]; then
    SAVED_FONTS="$(mktemp)"
    cp "$DEST/modules/fonts.json" "$SAVED_FONTS"
  fi
  rm -rf "$DEST"
  mkdir -p "$DEST"
  ITEMS=(SKILL.md scripts references examples fonts presets modules)
  if [ "$WITH_EXTRAS" -eq 1 ]; then
    ITEMS+=(extras)
  fi
  for ITEM in "${ITEMS[@]}"; do
    if [ -e "$SRC/$ITEM" ]; then
      cp -r "$SRC/$ITEM" "$DEST/$ITEM"
    fi
  done
  if [ -n "$SAVED_FONTS" ] && [ -n "$PY_BIN" ] && [ -f "$DEST/modules/fonts.json" ]; then
    "$PY_BIN" - "$SAVED_FONTS" "$DEST/modules/fonts.json" <<'PY' || true
import json, pathlib, sys
old_p, new_p = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
old_d = json.loads(old_p.read_text(encoding='utf-8-sig'))
new_d = json.loads(new_p.read_text(encoding='utf-8-sig'))
cp = old_d.get('custom_pairings') or {}
if cp:
    merged = dict(new_d.get('custom_pairings') or {})
    merged.update(cp)
    new_d['custom_pairings'] = merged
    new_p.write_text(json.dumps(new_d, indent=2), encoding='utf-8')
    print(f'  preserved {len(cp)} custom font pair(s)')
PY
    rm -f "$SAVED_FONTS"
  fi
  echo "Installed Knit -> $DEST"
done

if [ "$INSTALL_DEPS" -eq 1 ] && [ -n "$PY_BIN" ]; then
  echo ""
  echo "Installing Python dependencies..."
  "$PY_BIN" -m pip install -r "$SRC/requirements.txt"
fi

echo ""
echo "=== Runtime Check ==="
for TOOL in python3 ffmpeg ffprobe; do
  if command -v "$TOOL" >/dev/null 2>&1; then
    echo "  $TOOL : OK"
  else
    echo "  $TOOL : MISSING (install & add to PATH)"
  fi
done
if [ -n "$PY_BIN" ]; then
  "$PY_BIN" -c "import importlib.util; req=['cv2','PIL','numpy','edge_tts']; opt=['playwright','google.genai']; print('  core pkgs  :', {k: bool(importlib.util.find_spec(k)) for k in req}); print('  opt pkgs   :', {k: bool(importlib.util.find_spec(k)) for k in opt})"
fi
if [ "$WITH_EXTRAS" -eq 1 ]; then
  echo "Done (with extras/). Optional MCP config: see mcp.json.example"
else
  echo "Done (lean core; pass --with-extras for optional AI/font/grade modules). Optional MCP config: see mcp.json.example"
fi
