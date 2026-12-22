# Install Knit into Claude Code, Hermes, Codex, and ~/.agents skills folders
$ErrorActionPreference = "Stop"
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$targets = @(
  "$HOME\.claude\skills\knit",
  "$HOME\.hermes\skills\knit",
  "$HOME\.codex\skills\knit",
  "$HOME\.agents\skills\knit"
)

foreach ($dest in $targets) {
  $parent = Split-Path -Parent $dest
  if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
  if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
  New-Item -ItemType Directory -Force -Path $dest | Out-Null
  Copy-Item -Force "$src\SKILL.md" "$dest\SKILL.md"
  Copy-Item -Recurse -Force "$src\scripts" "$dest\scripts"
  Copy-Item -Recurse -Force "$src\references" "$dest\references"
  Copy-Item -Recurse -Force "$src\examples" "$dest\examples"
  if (Test-Path "$src\fonts") { Copy-Item -Recurse -Force "$src\fonts" "$dest\fonts" }
  if (Test-Path "$src\presets") { Copy-Item -Recurse -Force "$src\presets" "$dest\presets" }
  if (Test-Path "$src\modules") { Copy-Item -Recurse -Force "$src\modules" "$dest\modules" }
  Write-Host "Installed Knit -> $dest"
}
Write-Host "`nDone. Dependencies: pip install -r requirements.txt (+ ffmpeg on PATH)"
