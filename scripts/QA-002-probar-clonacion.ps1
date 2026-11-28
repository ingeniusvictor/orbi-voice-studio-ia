# ORBI Voice Studio IA — QA-002: clonación con muestra autorizada
# Usa el motor externo de referencia sin modificarlo.
# Los WAV y las muestras permanecen en la ASUS, nunca se suben a GitHub.
param(
    [string]$NombreVoz = "Narrador1",
    [string]$Texto = "Hola, esta es una prueba de voz de ORBI Voice Studio IA."
)

$ErrorActionPreference = "Stop"
$referencia = "C:\ORBI\REFERENCIAS\Clonar-voz"
$motor = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages\ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe\llama-tts.exe"
$modelo = Join-Path $referencia "modelo\Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf"
$vocoder = Join-Path $referencia "modelo\mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf"
$directorioVoces = Join-Path $referencia "voces"

foreach ($archivo in @($motor, $modelo, $vocoder)) {
    if (-not (Test-Path -LiteralPath $archivo -PathType Leaf)) {
        throw "Archivo requerido no encontrado: $archivo"
    }
}

if (-not (Test-Path -LiteralPath $directorioVoces -PathType Container)) {
    throw "No hay biblioteca de voces: $directorioVoces"
}

# El programa original guarda cada muestra en voces/<id>/referencia.wav
# y el nombre visible en voces/<id>/voz.json.
$coincidencias = @(
    Get-ChildItem -LiteralPath $directorioVoces -Directory | ForEach-Object {
        $metadata = Join-Path $_.FullName "voz.json"
        $wav = Join-Path $_.FullName "referencia.wav"
        if ((Test-Path -LiteralPath $metadata) -and (Test-Path -LiteralPath $wav)) {
            try {
                $datos = Get-Content -LiteralPath $metadata -Raw -Encoding UTF8 | ConvertFrom-Json
                if ($datos.nombre -eq $NombreVoz) {
                    $wav
                }
            } catch {
                Write-Warning "No se pudo interpretar $metadata"
            }
        }
    }
)

if ($coincidencias.Count -ne 1) {
    $nombres = @(
        Get-ChildItem -LiteralPath $directorioVoces -Directory | ForEach-Object {
            $metadata = Join-Path $_.FullName "voz.json"
            if (Test-Path -LiteralPath $metadata) {
                try { (Get-Content -LiteralPath $metadata -Raw -Encoding UTF8 | ConvertFrom-Json).nombre } catch {}
            }
        }
    )
    throw "No se encontro una unica muestra para la voz solicitada. Nombre: $NombreVoz. Coincidencias: $($coincidencias.Count). Disponibles: $($nombres -join ', ')"
}

$salidas = Join-Path (Split-Path -Parent $PSScriptRoot) "salidas"
New-Item -ItemType Directory -Force -Path $salidas | Out-Null
$nombreArchivo = "qa002_clonacion_" + (Get-Date -Format "yyyyMMdd_HHmmss") + ".wav"
$salida = Join-Path $salidas $nombreArchivo

Write-Host "`n=== QA-002 CLONACION LOCAL (MUESTRA AUTORIZADA) ===" -ForegroundColor Cyan
Write-Host "Voz: $NombreVoz"
Write-Host "GPU: NVIDIA / Vulkan0"
Write-Host "Contexto: 2048"
Write-Host "Salida: $salida"

$inicio = Get-Date
& $motor -m $modelo -mm $vocoder -p $Texto --tts-lang es `
    --tts-speaker-file $coincidencias[0] -o $salida `
    -c 2048 -n 120 -ngl 99 --device Vulkan0 -mmdev Vulkan0

$codigo = $LASTEXITCODE
$tiempo = [math]::Round(((Get-Date) - $inicio).TotalSeconds, 2)

Write-Host "`nCodigo: $codigo | Tiempo: $tiempo segundos" -ForegroundColor Cyan
if (($codigo -ne 0) -or (-not (Test-Path -LiteralPath $salida))) {
    throw "No se genero WAV valido. Conserva el registro de llama-tts para diagnostico."
}

if (Get-Command ffprobe -ErrorAction SilentlyContinue) {
    & ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 $salida
}

Write-Host "WAV generado: $salida" -ForegroundColor Green
Start-Process -FilePath $salida
