[CmdletBinding()]
param(
    [int]$Port = 38473,
    [string]$PlotterHubUrl = "http://[2003:cc:5f20:7d3:ba27:ebff:feec:87a3]",
    [string[]]$AllowedOrigin = @(
        "http://127.0.0.1:38473",
        "http://my-raspi.local",
        "http://plotterhub.local",
        "http://[2003:cc:5f20:7d3:ba27:ebff:feec:87a3]"
    )
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$environment = Join-Path $repoRoot ".planner-venv"
$environmentPython = Join-Path $environment "Scripts\python.exe"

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
    if ($LASTEXITCODE -ne 0) { throw "Could not create the planner environment." }
}

& $environmentPython -c "from lxml import etree; from pyaxidraw import axidraw" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing the isolated Plotter Hub planner (first run only)..."
    & $environmentPython -m pip --isolated install `
        --index-url https://pypi.org/simple `
        -r (Join-Path $repoRoot "requirements-planner.txt")
    if ($LASTEXITCODE -ne 0) { throw "Could not install planner dependencies." }
}

if (-not $AllowedOrigin.Count) {
    throw "At least one Plotter Hub origin must be allowed."
}

$plannerArguments = @(
    (Join-Path $PSScriptRoot "planner_companion.py"),
    "--port", $Port,
    "--plotterhub-url", $PlotterHubUrl
)
foreach ($origin in $AllowedOrigin) {
    $plannerArguments += @("--allow-origin", $origin)
}
& $environmentPython @plannerArguments
exit $LASTEXITCODE
