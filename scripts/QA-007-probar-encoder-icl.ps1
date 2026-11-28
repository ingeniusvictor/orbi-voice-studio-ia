# ORBI QA-007 - isolated ICL candidate. PowerShell 5.1, ASCII.
$ErrorActionPreference = 'Stop'
$root = 'C:\ORBI\ORBI-VOICE-STUDIO-IA'
$reference = 'C:\ORBI\REFERENCIAS\Clonar-voz'
$python = Join-Path $root '.venv\Scripts\python.exe'
$exe = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages\ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe\llama-tts.exe'
$model = Join-Path $reference 'modelo\Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf'
$lab = Join-Path $reference 'modelo\icl-lab'
$mm = Join-Path $lab 'mmproj-qwen3-tts-1.7b-icl-bf16.gguf'
$part = $mm + '.part'
$sha = 'a143a099b176668c2c768a9f54bf3c19471d3842427889ae1704fff6298a4233'
$url = 'https://huggingface.co/AXERA-TECH/Qwen3-TTS-1.7B-AX8860-llama.cpp/resolve/648a71ee48e9f258ec75f45f5d2002f715fbbb18/mmproj-qwen3-tts-1.7b-bf16.gguf'
foreach ($p in @($python,$exe,$model)) {
    if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "Missing: $p" }
}
New-Item -ItemType Directory -Path $lab -Force | Out-Null
Write-Host '=== ICL CANDIDATE: DOWNLOAD AND INTEGRITY ===' -ForegroundColor Cyan
if (-not (Test-Path -LiteralPath $mm)) {
    if ((Test-Path -LiteralPath $part) -and ((Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash -eq $sha)) {
        Move-Item -LiteralPath $part -Destination $mm
    } else {
        & curl.exe -L --fail --retry 3 -C - -o $part $url
        if ($LASTEXITCODE -ne 0) { throw 'Download incomplete. Run this script again to resume.' }
        if ((Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash -ne $sha) {
            throw "SHA256 mismatch. Inspect or remove only the candidate partial file: $part"
        }
        Move-Item -LiteralPath $part -Destination $mm
    }
}
if ((Get-FileHash -LiteralPath $mm -Algorithm SHA256).Hash -ne $sha) {
    throw 'Candidate SHA256 mismatch. Original model remains unchanged.'
}
Write-Host 'SHA256 OK' -ForegroundColor Green
@'
import mmap
import sys
with open(sys.argv[1], "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
    ok = m[:4] == b"GGUF" and m.find(b"a.gen.enc.quant.rest.codebook.weight") >= 0
    print("ICL encoder marker:", "PRESENT" if ok else "NOT FOUND")
    sys.exit(0 if ok else 2)
'@ | & $python - $mm
if ($LASTEXITCODE -ne 0) { throw 'Candidate lacks the upstream encoder marker. Do not run it.' }

$voices = @(Get-ChildItem (Join-Path $root 'data\voces') -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'referencia.wav') })
if ($voices.Count -eq 0) { throw 'No local ORBI reference voice found.' }
for ($i=0; $i -lt $voices.Count; $i++) {
    $meta = Get-Content (Join-Path $voices[$i].FullName 'voz.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    Write-Host ('[{0}] {1}' -f ($i+1), $meta.nombre)
}
[int]$index = 0
if (-not [int]::TryParse((Read-Host 'Select voice number'), [ref]$index)) { throw 'Invalid number.' }
if ($index -lt 1 -or $index -gt $voices.Count) { throw 'Invalid selection.' }
if ((Read-Host 'Voice owner permission confirmed? Type S').Trim().ToUpperInvariant() -ne 'S') { throw 'Cancelled.' }
$wav = Join-Path $voices[$index-1].FullName 'referencia.wav'
Start-Process -FilePath $wav
$transcript = (Read-Host 'Exact words in reference recording').Trim()
if ($transcript.Length -lt 8) { throw 'Transcript too short.' }

$outDir = Join-Path $root 'salidas'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$prefix = Join-Path $outDir ('qa007_icl_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
$out = $prefix + '.wav'
$log = $prefix + '.log'
$target = 'Hola, esta es una prueba de voz. Quiero comprobar si esta grabacion se parece a mi voz real.'
$arguments = @('-m',$model,'-mm',$mm,'-p',$target,'--tts-lang','es','--tts-speaker-file',$wav,'--tts-speaker-text',$transcript,'-o',$out,'-c','2048','-n','120','-ngl','99','--device','Vulkan0','-mmdev','Vulkan0','--seed','42')
Write-Host '=== ICL CANDIDATE: GENERATION ===' -ForegroundColor Cyan
$watch = [Diagnostics.Stopwatch]::StartNew()
$old = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    $lines = @(& $exe @arguments 2>&1 | ForEach-Object { [string]$_ })
    $code = $LASTEXITCODE
} finally { $ErrorActionPreference = $old; $watch.Stop() }
$lines | Set-Content -LiteralPath $log -Encoding UTF8
$lines | Select-Object -Last 25 | ForEach-Object { Write-Host $_ }
Write-Host ('Exit code: ' + $code)
Write-Host ('Seconds: ' + [math]::Round($watch.Elapsed.TotalSeconds,2))
Write-Host ('Log: ' + $log)
if ($code -ne 0 -or -not (Test-Path -LiteralPath $out)) {
    Write-Host 'Candidate failed; original ORBI model unchanged.' -ForegroundColor Yellow
    exit 1
}
if (($lines -join ' ') -match 'no reference codes|speaker embedding only') {
    Write-Host 'FALLBACK: ICL did not activate.' -ForegroundColor Yellow
} else {
    Write-Host 'No fallback warning detected. Listen and verify fidelity; ICL not independently certified.' -ForegroundColor Green
}
if (Get-Command ffprobe -ErrorAction SilentlyContinue) {
    & ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 $out
}
Start-Process -FilePath $out
