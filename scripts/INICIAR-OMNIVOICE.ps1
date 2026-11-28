param(
    [ValidateSet('cpu','cuda')][string]$Device='cpu',
    [string]$PreviousReference='',
    [string]$PreviousRun=''
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location $root
function Run-Native {
    param([string]$Exe,[string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Proceso termino con codigo $LASTEXITCODE" }
}
$private=Join-Path $env:LOCALAPPDATA 'ORBI\Voice\OV02'
$models=Join-Path $private 'models'
$venv=Join-Path $root ".venv-ov02-$Device"
$python=Join-Path $venv 'Scripts\python.exe'
if (!(Test-Path $python)) {
    Run-Native -Exe 'py' -Arguments @('-3.11','-m','venv',$venv)
}
if ($Device -eq 'cuda') {
    Write-Host 'Preparando entorno CUDA independiente (no modifica CPU ni Qwen).' -ForegroundColor Cyan
    Run-Native -Exe $python -Arguments @('-m','pip','install','numpy','tokenizers','onnxruntime-gpu[cuda,cudnn]')
} else {
    & $python -c 'import onnxruntime, numpy, tokenizers'
    if ($LASTEXITCODE -ne 0) {
        Run-Native -Exe $python -Arguments @('-m','pip','install','numpy','tokenizers','onnxruntime')
    }
}
& $python -c 'import fastapi, uvicorn, multipart'
if ($LASTEXITCODE -ne 0) {
    Run-Native -Exe $python -Arguments @('-m','pip','install','fastapi','uvicorn','python-multipart')
}
Run-Native -Exe $python -Arguments @('-m','unittest','discover','-s','tests','-p','test_omnivoice_*.py','-v')
Run-Native -Exe $python -Arguments @('omnivoice_lab.py','--models',$models,'--check')
if ($Device -eq 'cuda') {
    Run-Native -Exe $python -Arguments @('-c','import onnxruntime as o; o.preload_dlls(); print(o.__version__, o.get_available_providers()); assert "CUDAExecutionProvider" in o.get_available_providers(), "CUDA no disponible"')
}
$asrVenv=Join-Path $root '.venv-ov02-asr'
$asrPython=Join-Path $asrVenv 'Scripts\python.exe'
if (!(Test-Path $asrPython)) {
    Run-Native -Exe 'py' -Arguments @('-3.11','-m','venv',$asrVenv)
}
& $asrPython -c 'import faster_whisper'
if ($LASTEXITCODE -ne 0) {
    Run-Native -Exe $asrPython -Arguments @('-m','pip','install','faster-whisper')
}
$asrModel=Join-Path $private 'whisper-base'
if (!(Test-Path (Join-Path $asrModel 'model.bin')) -or !(Test-Path (Join-Path $asrModel 'tokenizer.json')) -or !(Test-Path (Join-Path $asrModel 'config.json'))) {
    Run-Native -Exe $asrPython -Arguments @('reference_asr.py','--model',$asrModel,'--download')
}
$env:ORBI_OMNI_DEVICE=$Device
$env:PYTHONUTF8='1'
Remove-Item Env:ORBI_RESUME_REF,Env:ORBI_RESUME_RUN -ErrorAction SilentlyContinue
if ($PreviousReference -and $PreviousRun) {
    if (!(Test-Path -LiteralPath $PreviousReference -PathType Leaf) -or !(Test-Path -LiteralPath (Join-Path $PreviousRun 'ref.txt')) -or !(Test-Path -LiteralPath (Join-Path $PreviousRun 'target.txt'))) {
        throw 'La referencia o los archivos de la prueba anterior no existen.'
    }
    $env:ORBI_RESUME_REF=(Resolve-Path -LiteralPath $PreviousReference).Path
    $env:ORBI_RESUME_RUN=(Resolve-Path -LiteralPath $PreviousRun).Path
}
Write-Host 'ORBI Voice Studio OmniVoice: http://127.0.0.1:8092' -ForegroundColor Cyan
Write-Host 'Abre la URL en tu navegador cuando Uvicorn indique que esta listo. Ctrl+C detiene el servidor.'
Run-Native -Exe $python -Arguments @('-m','uvicorn','omnivoice_studio:app','--host','127.0.0.1','--port','8092')
