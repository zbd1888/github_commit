$ErrorActionPreference = "Stop"

$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptRoot
$Gui = Join-Path $RepoRoot "src\gui.py"

$env:PYTHONDONTWRITEBYTECODE = "1"
python -B $Gui

