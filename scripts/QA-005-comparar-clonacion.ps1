# ORBI Voice Studio IA - QA-005: voice cloning A/B with reference transcript.
# PowerShell 5.1 / ASCII. All recordings, logs and outputs stay on this PC.
$ErrorActionPreference = 'Stop'
$project = 'C:\ORBI\ORBI-VOICE-STUDIO-IA'
$reference = 'C:\ORBI\REFERENCIAS\Clonar-voz'
$exe = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages\ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe\llama-tts.exe'
$model = Join-Path $reference 'modelo\Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf'
$mmproj = Join-Path $reference 'modelo\mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf'
$voicesDir = Join-Path $project 'data\voces'
$outputDir = Join-Path $project 'salidas'

foreach ($path in @($exe, $model, $mmproj)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw ('Missing required file: ' + $path)
    }
}
if (-not (Test-Path -LiteralPath $voicesDir -PathType Container)) {
    throw 'No voices created in ORBI. Create a voice from the web interface first.'
}
$voices = @(
    Get-ChildItem -LiteralPath $voicesDir -Directory | ForEach-Object {
        $meta = Join-Path $_.FullName 'voz.json'
        $wav = Join-Path $_.FullName 'referencia.wav'
        if ((Test-Path -LiteralPath $meta) -and (Test-Path -LiteralPath $wav)) {
            try {
                $obj = Get-Content -LiteralPath $meta -Encoding UTF8 -Raw | ConvertFrom-Json
                [PSCustomObject]@{ Name = [string]$obj.nombre; File = $wav }
            } catch { Write-Warning ('Metadata not readable in ' + $_.Name) }
        }
    }
)
if ($voices.Count -eq 0) { throw 'No valid ORBI voice samples found.' }

Write-Host ''
Write-Host '=== AVAILABLE LOCAL VOICES ===' -ForegroundColor Cyan
for ($i = 0; $i -lt $voices.Count; $i++) {
    Write-Host ("[{0}] {1}" -f ($i + 1), $voices[$i].Name)
}
$selectionText = Read-Host 'Select the number of the authorized voice'
[int]$selection = 0
if (-not [int]::TryParse($selectionText, [ref]$selection)) { throw 'Please enter a number.' }
if (($selection -lt 1) -or ($selection -gt $voices.Count)) { throw 'Selected number is outside the list.' }
$voice = $voices[$selection - 1]
$permission = Read-Host 'Do you have this person permission for voice cloning? Type S to confirm'
if ($permission.Trim().ToUpperInvariant() -ne 'S') { throw 'Permission not confirmed. Test cancelled.' }

Write-Host ''
Write-Host 'Listen to the reference sample and enter EXACTLY what was spoken.'
Write-Host 'Do not paraphrase or add words.'
Start-Process -FilePath $voice.File
$refText = (Read-Host 'Exact transcript of the reference audio').Trim()
if ($refText.Length -lt 8) { throw 'Reference transcript is too short or empty.' }
$target = 'Hola, esta es una prueba de voz. Quiero comprobar si esta grabacion se parece a mi voz real.'

$oldEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try { $helpText = (& $exe --help 2>&1 | Out-String) }
finally { $ErrorActionPreference = $oldEap }
if ($helpText -notmatch 'tts-speaker-text') {
    throw 'This version of llama-tts does not advertise --tts-speaker-text. Do not replace any model files yet.'
}

New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
$prefix = Join-Path $outputDir ('qa005_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))

function Invoke-VoiceTest {
    param(
        [string]$Label,
        [string]$Transcript,
        [string]$OutputWav,
        [string]$LogFile
    )
    $arguments = @(
        '-m', $model, '-mm', $mmproj, '-p', $target, '--tts-lang', 'es',
        '--tts-speaker-file', $voice.File, '-o', $OutputWav,
        '-c', '2048', '-n', '120', '-ngl', '99', '--device', 'Vulkan0',
        '-mmdev', 'Vulkan0', '--seed', '42'
    )
    if (-not [string]::IsNullOrWhiteSpace($Transcript)) {
        $arguments += @('--tts-speaker-text', $Transcript)
    }
    Write-Host ''
    Write-Host ('=== ' + $Label + ' ===') -ForegroundColor Cyan
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    $oldEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = @(& $exe @arguments 2>&1 | ForEach-Object { [string]$_ })
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $oldEap
        $watch.Stop()
    }
    $output | Set-Content -LiteralPath $LogFile -Encoding UTF8
    Write-Host ('Exit code: ' + $exitCode)
    Write-Host ('Elapsed seconds: ' + [math]::Round($watch.Elapsed.TotalSeconds, 2))
    Write-Host ('Log: ' + $LogFile)
    $output | Select-Object -Last 14 | ForEach-Object { Write-Host $_ }
    if (($exitCode -ne 0) -or (-not (Test-Path -LiteralPath $OutputWav))) {
        Write-Host 'No WAV generated for this mode.' -ForegroundColor Yellow
        return $false
    }
    if (Get-Command ffprobe -ErrorAction SilentlyContinue) {
        $duration = & ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 $OutputWav
        Write-Host ('WAV duration: ' + $duration + ' seconds') -ForegroundColor Green
    }
    Write-Host ('File: ' + $OutputWav) -ForegroundColor Green
    return $true
}

$fileA = $prefix + '_A_speaker.wav'
$fileB = $prefix + '_B_transcript.wav'
$successA = Invoke-VoiceTest -Label 'A: speaker-only (no transcript)' -Transcript '' -OutputWav $fileA -LogFile ($prefix + '_A.log')
$successB = Invoke-VoiceTest -Label 'B: transcript provided (possible ICL)' -Transcript $refText -OutputWav $fileB -LogFile ($prefix + '_B.log')

Write-Host ''
Write-Host '=== A/B TEST RESULTS ===' -ForegroundColor Cyan
Write-Host ('A success: ' + $successA + ' | B success: ' + $successB)
if ($successA) { Start-Process -FilePath $fileA }
if ($successB) {
    Write-Host 'After listening to A, play B:'
    Write-Host $fileB
}
Write-Host 'If logs show fallback or B is not more similar, the mmproj may lack the speech tokenizer encoder required for ICL.'
Write-Host 'Logs and WAVs remain in the local ignored salidas folder.'
