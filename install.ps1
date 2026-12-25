# Install Knit into Claude Code, Antigravity (AGY), Hermes, Codex, and ~/.agents skills folders.
# Preserves user-learned custom_pairings in modules/fonts.json across upgrades and checks runtime deps.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File install.ps1
#   powershell -ExecutionPolicy Bypass -File install.ps1 -InstallDeps -WithExtras
param(
  [switch]$InstallDeps,
  [switch]$WithExtras
)
$ErrorActionPreference = "Stop"
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$targets = @(
  "$HOME\.claude\skills\knit",
  "$HOME\.gemini\config\skills\knit",
  "$HOME\.hermes\skills\knit",
  "$HOME\.codex\skills\knit",
  "$HOME\.agents\skills\knit"
)

function Merge-CustomFontPairings([string]$OldJson, [string]$NewJson) {
  if (-not (Test-Path $OldJson) -or -not (Test-Path $NewJson)) { return }
  try {
    $pyCode = @"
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
"@
    python -c $pyCode $OldJson $NewJson
  } catch {
    Write-Host "  [warn] Could not merge custom_pairings: $_"
  }
}

foreach ($dest in $targets) {
  $parent = Split-Path -Parent $dest
  if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
  $savedFontsTmp = $null
  $oldFonts = Join-Path $dest "modules\fonts.json"
  if (Test-Path $oldFonts) {
    $savedFontsTmp = [System.IO.Path]::GetTempFileName()
    Copy-Item -Force $oldFonts $savedFontsTmp
  }
  if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
  New-Item -ItemType Directory -Force -Path $dest | Out-Null
  $items = @("SKILL.md", "scripts", "references", "examples", "fonts", "presets", "modules")
  if ($WithExtras) { $items += "extras" }
  foreach ($item in $items) {
    $p = Join-Path $src $item
    if (Test-Path $p) {
      if ((Get-Item $p).PSIsContainer) {
        Copy-Item -Recurse -Force $p (Join-Path $dest $item)
      } else {
        Copy-Item -Force $p (Join-Path $dest $item)
      }
    }
  }
  if ($savedFontsTmp) {
    Merge-CustomFontPairings $savedFontsTmp (Join-Path $dest "modules\fonts.json")
    Remove-Item -Force $savedFontsTmp -ErrorAction SilentlyContinue
  }
  Write-Host "Installed Knit -> $dest"
}

if ($InstallDeps) {
  Write-Host "`nInstalling Python dependencies..."
  python -m pip install -r (Join-Path $src "requirements.txt")
}

Write-Host "`n=== Runtime Check ==="
foreach ($tool in @("python", "ffmpeg", "ffprobe")) {
  $ok = [bool](Get-Command $tool -ErrorAction SilentlyContinue)
  Write-Host ("  {0,-10} : {1}" -f $tool, ($(if ($ok) { "OK" } else { "MISSING (install & add to PATH)" })))
}
python -c "import importlib.util; req=['cv2','PIL','numpy','edge_tts']; opt=['playwright','google.genai']; print('  core pkgs  :', {k: bool(importlib.util.find_spec(k)) for k in req}); print('  opt pkgs   :', {k: bool(importlib.util.find_spec(k)) for k in opt})"
Write-Host "`nDone. Lean core installed ($(if ($WithExtras) { 'with extras/' } else { 'pass -WithExtras for optional AI/font/grade modules' })). Optional MCP config: see mcp.json.example"
