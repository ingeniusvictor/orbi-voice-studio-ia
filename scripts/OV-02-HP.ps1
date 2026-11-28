param(
    [ValidateSet('cpu','cuda')][string]$Device = 'cpu',
    [switch]$Download,
    [switch]$Clone
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
function Run-Native {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Proceso termino con codigo $LASTEXITCODE" }
}
$gpu = & nvidia-smi --query-gpu=name --format=csv,noheader
if ($LASTEXITCODE -ne 0 -or ($gpu -join ' ') -notmatch 'RTX 2060') { throw 'Este piloto esta reservado al HP RTX 2060.' }
$venv = Join-Path $root ".venv-ov02-$Device"
if (!(Test-Path (Join-Path $venv 'Scripts\python.exe'))) {
    Run-Native -Exe 'py' -Arguments @('-3.11','-m','venv',$venv)
}
$python = Join-Path $venv 'Scripts\python.exe'
$runtime = if ($Device -eq 'cuda') {'onnxruntime-gpu'} else {'onnxruntime'}
Run-Native -Exe $python -Arguments @('-m','pip','install','numpy','tokenizers',$runtime)
$private = Join-Path $env:LOCALAPPDATA 'ORBI\Voice\OV02'
$models = Join-Path $private 'models'
New-Item -ItemType Directory -Force -Path $private | Out-Null
& $python -m pip freeze | Set-Content -Encoding UTF8 (Join-Path $private "requirements-$Device.txt")
if ($LASTEXITCODE -ne 0) { throw 'No se pudo registrar dependencias' }
Run-Native -Exe $python -Arguments @('-m','unittest','discover','-s','tests','-p','test_omnivoice_lab.py','-v')
Run-Native -Exe $python -Arguments @('-c','import onnxruntime as o; print(o.__version__, o.get_available_providers())')
if ($Download -or $Clone) {
    Write-Host 'Los pesos OmniVoice se mantienen en I+D/no comercial. Revise las licencias de los repositorios de origen.'
    if ((Read-Host 'Escriba ACEPTO para continuar').Trim() -ne 'ACEPTO') { throw 'Cancelado' }
}
if ($Download) {
    Run-Native -Exe $python -Arguments @('omnivoice_lab.py','--models',$models,'--download','--accept-research-license')
} else {
    Run-Native -Exe $python -Arguments @('omnivoice_lab.py','--models',$models,'--check')
}
if (!$Clone) { return }
if ((Read-Host 'Confirma que la voz es propia o tienes autorizacion? Escriba SI').Trim() -ne 'SI') { throw 'Cancelado' }
Write-Host 'Formatos: WAV, MP3, M4A, AAC, FLAC, OGG, OPUS, WEBM, WMA y otros decodificables por FFmpeg.'
Write-Host 'Referencia de 2 a 12 segundos. El original se conserva.'
if (!(Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Warning 'FFmpeg no disponible en PATH. Solo PCM16 compatible.'
}
while ($true) {
    $ref = (Read-Host 'Arrastra o introduce la ruta del audio autorizado').Trim().Trim('"')
    if (!(Test-Path -LiteralPath $ref -PathType Leaf)) {
        Write-Warning 'Referencia no encontrada. Intenta de nuevo.'
        continue
    }
    & $python omnivoice_lab.py --models $models --reference $ref --inspect-reference --consent
    if ($LASTEXITCODE -eq 0) { break }
    Write-Warning 'Selecciona otro audio valido (Ctrl+C para cancelar).'
}
$transcript = Read-Host 'Transcripcion literal de la referencia'
$text = Read-Host 'Texto corto a generar (misma frase que Android)'
if ([string]::IsNullOrWhiteSpace($transcript) -or [string]::IsNullOrWhiteSpace($text)) { throw 'Textos vacios' }
$run = Join-Path $private ('run-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
$transcriptFile = Join-Path $run 'ref.txt'
$textFile = Join-Path $run 'target.txt'
$output = Join-Path $run 'clone.wav'
Set-Content -LiteralPath $transcriptFile -Value $transcript -Encoding UTF8
Set-Content -LiteralPath $textFile -Value $text -Encoding UTF8
Run-Native -Exe $python -Arguments @('omnivoice_lab.py','--models',$models,'--device',$Device,'--reference',$ref,'--transcript',$transcriptFile,'--text',$textFile,'--output',$output,'--steps','8','--consent','--accept-research-license')
Write-Host "WAV local: $output"
Start-Process -FilePath $output
