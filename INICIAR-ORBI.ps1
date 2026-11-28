# ORBI Voice Studio IA — lanzamiento aislado Windows (Python 3.12)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "Creando entorno virtual local..." -ForegroundColor Cyan
    py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "No se pudo crear .venv." }
    & ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "No se pudieron instalar dependencias." }
}

Write-Host "ORBI Voice Studio IA — http://127.0.0.1:8091" -ForegroundColor Green
Write-Host "Contexto GPU ASUS: 2048; dispositivo: Vulkan0"
Write-Host "Para detener: Ctrl+C"
& ".\.venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8091
