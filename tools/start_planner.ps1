[CmdletBinding()]
param([int]$Port = 38473)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$environment = Join-Path $repoRoot ".planner-venv"
$environmentPython = Join-Path $environment "Scripts\python.exe"
$tokenPath = Join-Path $repoRoot ".planner-token"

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

if (-not (Test-Path -LiteralPath $tokenPath)) {
    $bytes = New-Object byte[] 24
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
    $token = [Convert]::ToBase64String($bytes).TrimEnd("=").Replace("+", "-").Replace("/", "_")
    Set-Content -LiteralPath $tokenPath -Value $token -NoNewline
}
$token = (Get-Content -LiteralPath $tokenPath -Raw).Trim()

& $environmentPython (Join-Path $PSScriptRoot "planner_companion.py") `
    --token $token --port $Port
exit $LASTEXITCODE
