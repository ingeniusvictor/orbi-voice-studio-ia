# ORBI Voice Studio IA - launcher Windows PowerShell 5.1 (ASCII-only)
# Keep ASCII text: Windows PowerShell 5.1 may misread UTF-8 without BOM.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-Host 'Creating isolated Python 3.12 environment...' -ForegroundColor Cyan
    py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python venv.' }
}

$check = & $python -c 'import fastapi, uvicorn, multipart'
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing ORBI dependencies in isolated venv...' -ForegroundColor Cyan
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Could not install Python dependencies.' }
}

Write-Host 'ORBI Voice Studio IA - http://127.0.0.1:8091' -ForegroundColor Green
Write-Host 'ASUS GPU profile: Vulkan0, 2048 context tokens'
Write-Host 'Stop with Ctrl+C'
& $python -m uvicorn main:app --host 127.0.0.1 --port 8091
if ($LASTEXITCODE -ne 0) { throw 'ORBI backend finished with an error.' }
