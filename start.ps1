param(
    [string]$EnvFile = '.env',
    [int]$Port = 8765
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$scoutPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $scoutPython)) {
    $scoutPython = Join-Path $PSScriptRoot '../.venv/Scripts/python.exe'
}
if (-not (Test-Path -LiteralPath $scoutPython)) {
    throw 'Create a virtual environment and install the project as described in README.md.'
}
$env:SCOUT_ENV_FILE = $EnvFile
& $scoutPython -m uvicorn scout.web:app --host 127.0.0.1 --port $Port
