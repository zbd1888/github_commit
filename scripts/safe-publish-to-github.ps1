param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$ProjectPath,

    [Parameter(Mandatory = $false)]
    [string]$RepoName,

    [Parameter(Mandatory = $true)]
    [ValidateSet("public", "private")]
    [string]$Visibility
)

$ErrorActionPreference = "Stop"

$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptRoot
$Main = Join-Path $RepoRoot "src\main.py"

if (-not (Test-Path -LiteralPath $ProjectPath -PathType Container)) {
    Write-Error "Please provide a project folder path."
}

$env:PYTHONDONTWRITEBYTECODE = "1"
$ArgsList = @("-B", $Main, $ProjectPath, "--publish", "--visibility", $Visibility)
if ($RepoName) {
    $ArgsList += @("--repo-name", $RepoName)
}

python @ArgsList

Write-Host ""
Write-Host "Press Enter to close..."
[void][System.Console]::ReadLine()
