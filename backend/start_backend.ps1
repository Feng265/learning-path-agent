$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ProjectDir "venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
  Write-Error "Cannot find backend venv python: $Python"
}

Set-Location $ProjectDir
& $Python -m uvicorn api_app:app --reload --host 127.0.0.1 --port 8000
