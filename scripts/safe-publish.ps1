param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$ProjectPath
)

$ErrorActionPreference = "Stop"

$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptRoot
$Main = Join-Path $RepoRoot "src\main.py"

if (-not (Test-Path -LiteralPath $ProjectPath -PathType Container)) {
    Write-Error "Please provide a project folder path."
}

$env:PYTHONDONTWRITEBYTECODE = "1"
python -B $Main $ProjectPath --apply

Write-Host ""
Write-Host "Press Enter to close..."
[void][System.Console]::ReadLine()
