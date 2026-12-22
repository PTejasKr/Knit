#!/usr/bin/env bash
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for DEST in \
  "$HOME/.claude/skills/knit" \
  "$HOME/.hermes/skills/knit" \
  "$HOME/.codex/skills/knit" \
  "$HOME/.agents/skills/knit"
do
  mkdir -p "$(dirname "$DEST")"
  rm -rf "$DEST"
  mkdir -p "$DEST"
  cp "$SRC/SKILL.md" "$DEST/SKILL.md"
  cp -r "$SRC/scripts" "$DEST/scripts"
  cp -r "$SRC/references" "$DEST/references"
  cp -r "$SRC/examples" "$DEST/examples"
  [ -d "$SRC/fonts" ] && cp -r "$SRC/fonts" "$DEST/fonts"
  [ -d "$SRC/presets" ] && cp -r "$SRC/presets" "$DEST/presets"
  [ -d "$SRC/modules" ] && cp -r "$SRC/modules" "$DEST/modules"
  echo "Installed Knit -> $DEST"
done
echo "Done. Dependencies: pip install -r requirements.txt (+ ffmpeg on PATH)"
