# Install this repo as a DSH skill into the current workspace.
# Usage:  pwsh ./install.ps1        (run from the repo root)
$ErrorActionPreference = "Stop"

$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
$dest = Join-Path (Get-Location) ".dsh\skills\reading-handout"

New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item (Join-Path $repo "skill\SKILL.md") (Join-Path $dest "SKILL.md") -Force

Write-Output "Installed skill -> $dest"
Write-Output "Also make sure build_handout.py is reachable, e.g. keep this repo folder in the workspace."
