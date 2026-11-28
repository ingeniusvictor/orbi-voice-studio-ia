# ORBI QA-008 - convert official Qwen weights using upstream ICL converter.
# Windows PowerShell 5.1, ASCII. No modification to the active ORBI models.
$ErrorActionPreference = 'Stop'
$lab = 'C:\ORBI\LABS\QWEN3-TTS-ICL'
$source = Join-Path $lab 'llama.cpp'
$weights = Join-Path $lab 'qwen-official'
$venv = Join-Path $lab '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
$revision = '8c16babba5d4c66e28a19d86e572e4b04f522d52'
$out = Join-Path $lab 'mmproj-Qwen3-TTS-12Hz-1.7B-Base-ICL-Q8_0.gguf'
$partial = Join-Path $lab 'mmproj-build-ICL-Q8_0.gguf'

function Check-Exit([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw ('Failed: ' + $step + ' (exit ' + $LASTEXITCODE + ')') }
}

New-Item -ItemType Directory -Force -Path $lab | Out-Null
Write-Host '=== QA-008 OFFICIAL ICL CONVERSION ===' -ForegroundColor Cyan
$drive = Get-PSDrive C
Write-Host ('Free space C: ' + [math]::Round($drive.Free / 1GB, 2) + ' GiB')
if (-not (Test-Path $out)) {
    if ($drive.Free -lt 10GB) { throw 'At least 10 GiB free space required before conversion.' }
}
if (-not (Test-Path (Join-Path $source '.git'))) {
    git init $source
    Check-Exit 'git init'
    git -C $source remote add origin https://github.com/ggml-org/llama.cpp.git
    Check-Exit 'git remote'
}
# An initialized repository can have an unborn HEAD. Probe quietly
# without turning native stderr into a terminating PS 5.1 error.
$head = $null
$previousEap = $ErrorActionPreference
try {
    $ErrorActionPreference = 'Continue'
    $probe = & git -C $source rev-parse --verify --quiet HEAD 2>$null
    if ($LASTEXITCODE -eq 0) { $head = [string]$probe }
} finally {
    $ErrorActionPreference = $previousEap
}
if ($head -ne $revision) {
    $previousEap = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        git -C $source fetch --depth 1 origin $revision
        Check-Exit 'fetch exact upstream revision'
        git -C $source checkout --detach FETCH_HEAD
        Check-Exit 'checkout exact upstream revision'
    } finally {
        $ErrorActionPreference = $previousEap
    }
}
$head = & git -C $source rev-parse HEAD
Check-Exit 'verify upstream revision'
if ($head -ne $revision) { throw 'Unexpected converter revision.' }
$converter = Join-Path $source 'convert_hf_to_gguf.py'
$mapping = Join-Path $source 'conversion\qwen3tts.py'
if (-not (Select-String -LiteralPath $mapping -SimpleMatch 'encoder.downsample.conv.weight' -Quiet)) {
    throw 'ICL source mapping missing.'
}

if (-not (Test-Path $python)) {
    py -3.12 -m venv $venv
    Check-Exit 'create isolated conversion environment'
}
# Use CPU PyTorch. Conversion does not require CUDA.
& $python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.11.0'
Check-Exit 'install CPU torch'
& $python -m pip install -r (Join-Path $source 'requirements\requirements-convert_hf_to_gguf.txt')
Check-Exit 'install upstream converter dependencies'

Write-Host '=== OFFICIAL QWEN WEIGHTS ===' -ForegroundColor Cyan
@'
import sys
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="Qwen/Qwen3-TTS-12Hz-1.7B-Base",
    revision="fd4b254389122332181a7c3db7f27e918eec64e3",
    local_dir=sys.argv[1],
    allow_patterns=["*.json", "*.txt", "*.safetensors"],
)
'@ | & $python - $weights
Check-Exit 'download pinned Qwen weights'

Write-Host '=== VERIFY ORIGINAL SPEECH TOKENIZER ===' -ForegroundColor Cyan
@'
import sys
from pathlib import Path
from safetensors import safe_open
p = Path(sys.argv[1]) / "speech_tokenizer" / "model.safetensors"
with safe_open(str(p), framework="pt", device="cpu") as f:
    keys = set(f.keys())
    assert "encoder.downsample.conv.weight" in keys, "Reference encoder missing"
    assert any(k.startswith("encoder.encoder_transformer.layers.") for k in keys), "Transformer missing"
    print("Original encoder and transformer: PRESENT")
'@ | & $python - $weights
Check-Exit 'verify source encoder'

if (-not (Test-Path $out)) {
    Write-Host '=== CONVERT MMPROJ Q8_0 ON CPU ===' -ForegroundColor Cyan
    $env:CUDA_VISIBLE_DEVICES = '-1'
    & $python $converter $weights --mmproj --outtype q8_0 --outfile $partial
    Check-Exit 'convert official mmproj'
    if (-not (Test-Path $partial -PathType Leaf)) { throw 'Expected converted GGUF not found.' }
}
$inspect = $out
if (-not (Test-Path $out)) { $inspect = $partial }
Write-Host '=== VERIFY GGUF TENSOR DIRECTORY ===' -ForegroundColor Cyan
@'
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "gguf-py"))
from gguf import GGUFReader
p = Path(sys.argv[2])
reader = GGUFReader(str(p))
names = {t.name for t in reader.tensors}
checks = {
    "ICL reference codebook": "a.gen.enc.quant.rest.codebook.weight" in names,
    "ICL transformer": any(n.startswith("a.gen.enc.tfm.blk.") for n in names),
    "Audio decoder": any(n.startswith("a.gen.wav.") for n in names),
}
for k, ok in checks.items():
    print(k + ": " + ("PRESENT" if ok else "MISSING"))
print("Tensor count:", len(names))
print("Size MiB:", round(p.stat().st_size / 1048576, 2))
sys.exit(0 if all(checks.values()) else 2)
'@ | & $python - $source $inspect
Check-Exit 'verify converted GGUF tensors'
if ($inspect -eq $partial) { Move-Item -LiteralPath $partial -Destination $out }
Write-Host '=== QA-008 CONVERSION PASSED ===' -ForegroundColor Green
Write-Host $out
Get-FileHash -LiteralPath $out -Algorithm SHA256
Write-Host 'Active ORBI files unchanged. Real ICL inference still needs validation.'
