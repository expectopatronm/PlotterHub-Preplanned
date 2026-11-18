[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$Source,

    [Parameter(Mandatory = $true, Position = 1)]
    [string]$Output,

    [ValidateRange(1, 8)]
    [int]$Model = 2
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$environment = Join-Path $repoRoot ".planner-venv"
$environmentPython = Join-Path $environment "Scripts\python.exe"
$sourcePath = (Resolve-Path -LiteralPath $Source).Path
$outputPath = [IO.Path]::GetFullPath($Output)

if (-not (Test-Path -LiteralPath $environmentPython)) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) {
        & $launcher.Source -3.12 -m venv $environment
        if ($LASTEXITCODE -ne 0) {
            & $launcher.Source -3 -m venv $environment
        }
    } else {
        $launcher = Get-Command python -ErrorAction Stop
        & $launcher.Source -m venv $environment
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create the planner Python environment."
    }
}

& $environmentPython -c "from lxml import etree; from pyaxidraw import axidraw" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing the isolated Plotter Hub planner (first run only)..."
    & $environmentPython -m pip --isolated install `
        --index-url https://pypi.org/simple `
        -r (Join-Path $repoRoot "requirements-planner.txt")
    if ($LASTEXITCODE -ne 0) {
        throw "Could not install the planner dependencies."
    }
}

& $environmentPython (Join-Path $PSScriptRoot "plan_svg.py") `
    $sourcePath $outputPath --model $Model
exit $LASTEXITCODE
