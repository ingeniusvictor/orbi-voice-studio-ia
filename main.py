"""ORBI Voice Studio IA — local-first Qwen3-TTS provider (MVP experimental).

Uses llama.cpp executable and GGUF model files already installed on the ASUS.
No code is imported from the external reference application.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import shutil
import threading
import time
import uuid
import wave
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
REFERENCE = Path(os.environ.get("ORBI_TTS_REFERENCE", r"C:\ORBI\REFERENCIAS\Clonar-voz"))
LLAMA_EXE = Path(
    os.environ.get(
        "ORBI_LLAMA_TTS",
        str(
            Path(os.environ.get("LOCALAPPDATA", ""))
            / "Microsoft"
            / "WinGet"
            / "Packages"
            / "ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe"
            / "llama-tts.exe"
        ),
    )
)
MODEL = REFERENCE / "modelo" / "Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf"
VOCODER = REFERENCE / "modelo" / "mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf"
VOICE_ROOT = REFERENCE / "voces"  # Legacy reference voices; read-only.
ORBI_VOICES = ROOT / "data" / "voces"  # New user-created voices live only in ORBI.
MAX_REFERENCE_BYTES = 20 * 1024 * 1024
ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".ogg", ".webm", ".flac"}
OUTPUTS = ROOT / "salidas"
OUTPUTS.mkdir(parents=True, exist_ok=True)
GPU = "Vulkan0"
CONTEXT = 2048
MAX_FRAMES = 120
LOCK = threading.Lock()

app = FastAPI(title="ORBI Voice Studio IA", version="0.2.0-dev", docs_url=None, redoc_url=None)


class GenerateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=350)
    voice_id: str | None = Field(default=None, max_length=32)


def source_ready() -> bool:
    return all(p.is_file() for p in (LLAMA_EXE, MODEL, VOCODER))


def public_voices() -> list[dict[str, str]]:
    """Show the older Narrador1 library and ORBI's own voice library."""
    results: list[dict[str, str]] = []
    if VOICE_ROOT.is_dir():
        for directory in sorted(VOICE_ROOT.iterdir()):
            if not directory.is_dir() or not re.fullmatch(r"[a-f0-9]{12}", directory.name):
                continue
            if not (directory / "referencia.wav").is_file():
                continue
            try:
                metadata = json.loads((directory / "voz.json").read_text(encoding="utf-8"))
                name = str(metadata.get("nombre", "Voz sin nombre"))[:80]
                results.append({"id": directory.name, "name": name})
            except (OSError, ValueError, TypeError, AttributeError):
                continue
    if ORBI_VOICES.is_dir():
        for directory in sorted(ORBI_VOICES.iterdir()):
            if not directory.is_dir() or not re.fullmatch(r"orbi_[a-f0-9]{12}", directory.name):
                continue
            if not (directory / "referencia.wav").is_file():
                continue
            try:
                metadata = json.loads((directory / "voz.json").read_text(encoding="utf-8"))
                name = str(metadata.get("nombre", "Voz sin nombre"))[:80]
                results.append({"id": directory.name, "name": name})
            except (OSError, ValueError, TypeError, AttributeError):
                continue
    return results


def voice_wav_path(voice_id: str) -> Path:
    if re.fullmatch(r"orbi_[a-f0-9]{12}", voice_id):
        return ORBI_VOICES / voice_id / "referencia.wav"
    if re.fullmatch(r"[a-f0-9]{12}", voice_id):
        return VOICE_ROOT / voice_id / "referencia.wav"
    raise HTTPException(status_code=404, detail="Voz no encontrada.")


def require_local_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in {"http://127.0.0.1:8091", "http://localhost:8091"}:
        raise HTTPException(status_code=403, detail="Origen no autorizado.")


@app.get("/")
def home() -> FileResponse:
    return FileResponse(ROOT / "web" / "index.html", media_type="text/html")


@app.get("/assets/voice-ui.js")
def voice_ui_script() -> FileResponse:
    return FileResponse(ROOT / "web" / "voice-ui.js", media_type="application/javascript")


@app.get("/api/status")
def status() -> dict:
    return {
        "app": "ORBI Voice Studio IA",
        "version": "0.2.0-dev",
        "provider": "Qwen3-TTS GGUF / llama.cpp",
        "ready": source_ready(),
        "checks": {
            "llama_tts": LLAMA_EXE.is_file(),
            "model_q4_k_m": MODEL.is_file(),
            "vocoder_q8": VOCODER.is_file(),
        },
        "device": GPU,
        "context": CONTEXT,
        "max_frames": MAX_FRAMES,
    }


@app.get("/api/voices")
def voices() -> list[dict[str, str]]:
    return public_voices()


@app.post("/api/voices", status_code=201)
async def add_voice(
    request: Request,
    audio: UploadFile = File(...),
    nombre: str = Form(...),
    consentimiento: bool = Form(...),
) -> dict:
    require_local_origin(request)
    if not consentimiento:
        raise HTTPException(status_code=400, detail="Confirma que tienes consentimiento para usar esta voz.")
    name = nombre.strip()
    if not 1 <= len(name) <= 80:
        raise HTTPException(status_code=400, detail="El nombre debe tener entre 1 y 80 caracteres.")
    ext = Path(audio.filename or "").suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Formato no permitido. Usa WAV, MP3, M4A, OGG, WEBM o FLAC.")
    if not shutil.which("ffmpeg"):
        raise HTTPException(status_code=503, detail="FFmpeg no esta instalado o no esta disponible en PATH.")

    # Bound input size; avoid leaving the raw recording in the app after conversion.
    contents = await audio.read(MAX_REFERENCE_BYTES + 1)
    await audio.close()
    if not contents:
        raise HTTPException(status_code=400, detail="El audio enviado esta vacio.")
    if len(contents) > MAX_REFERENCE_BYTES:
        raise HTTPException(status_code=413, detail="El archivo supera el limite de 20 MB.")

    voice_id = "orbi_" + uuid.uuid4().hex[:12]
    target = ORBI_VOICES / voice_id
    target.mkdir(parents=True, exist_ok=False)
    original = target / ("original" + ext)
    dest = target / "referencia.wav"
    try:
        original.write_bytes(contents)
        try:
            result = subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
                    "-y", "-i", str(original),
                    "-vn", "-t", "19", "-ac", "1", "-ar", "24000",
                    "-acodec", "pcm_s16le", str(dest),
                ],
                capture_output=True, text=True, errors="replace", timeout=45,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=408, detail="La conversion del audio excedio el tiempo permitido.")
        except OSError:
            raise HTTPException(status_code=500, detail="No se pudo ejecutar FFmpeg.")

        if result.returncode != 0 or not dest.is_file():
            raise HTTPException(status_code=422, detail="No se pudo convertir el archivo. Usa una grabacion de voz clara.")
        try:
            with wave.open(str(dest), "rb") as track:
                duration = track.getnframes() / track.getframerate()
                if track.getnchannels() != 1 or track.getframerate() != 24000:
                    raise ValueError("Formato WAV inesperado")
        except (OSError, wave.Error, ZeroDivisionError, ValueError):
            raise HTTPException(status_code=422, detail="El audio convertido no es un WAV valido.")
        if not 5 <= duration <= 18:
            raise HTTPException(
                status_code=422,
                detail=f"La muestra dura {duration:.1f} s. Graba entre 5 y 18 segundos de voz limpia.",
            )
        (target / "voz.json").write_text(
            json.dumps({"nombre": name, "duracion": round(duration, 2), "origen": "orbi"},
                       indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return {"id": voice_id, "name": name, "duration_seconds": round(duration, 2)}
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    finally:
        original.unlink(missing_ok=True)


@app.delete("/api/voices/{voice_id}")
def delete_voice(voice_id: str, request: Request) -> dict:
    require_local_origin(request)
    if not re.fullmatch(r"orbi_[a-f0-9]{12}", voice_id):
        raise HTTPException(status_code=403, detail="Solo puedes eliminar voces creadas en ORBI.")
    directory = ORBI_VOICES / voice_id
    if not directory.is_dir():
        raise HTTPException(status_code=404, detail="La voz no existe.")
    shutil.rmtree(directory)
    return {"ok": True}


@app.get("/api/voices/{voice_id}/audio")
def preview_voice(voice_id: str) -> FileResponse:
    if not re.fullmatch(r"(orbi_)?[a-f0-9]{12}", voice_id):
        raise HTTPException(status_code=404, detail="La voz no existe.")
    file = voice_wav_path(voice_id)
    if not file.is_file():
        raise HTTPException(status_code=404, detail="El audio no existe.")
    return FileResponse(file, media_type="audio/wav")


@app.post("/api/generate")
def generate(payload: GenerateRequest) -> dict:
    if not source_ready():
        raise HTTPException(status_code=503, detail="Falta llama-tts o alguno de los modelos GGUF.")
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Ingresa un texto.")
    voice_file: Path | None = None
    if payload.voice_id:
        voice = next((x for x in public_voices() if x["id"] == payload.voice_id), None)
        if voice is None:
            raise HTTPException(status_code=404, detail="La voz seleccionada no esta disponible.")
        voice_file = voice_wav_path(voice["id"])

    if not LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Ya existe una sintesis en curso. Intenta cuando termine.")

    name = "orbi_" + uuid.uuid4().hex[:16] + ".wav"
    output = OUTPUTS / name
    cmd = [
        str(LLAMA_EXE), "-m", str(MODEL), "-mm", str(VOCODER),
        "-p", text, "--tts-lang", "es", "-o", str(output),
        "-c", str(CONTEXT), "-n", str(MAX_FRAMES),
        "-ngl", "99", "--device", GPU, "-mmdev", GPU,
    ]
    if voice_file:
        cmd += ["--tts-speaker-file", str(voice_file)]

    start = time.perf_counter()
    try:
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, errors="replace", timeout=240,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            output.unlink(missing_ok=True)
            raise HTTPException(status_code=504, detail="La sintesis excedio el tiempo limite de 240 segundos.")
        except OSError:
            raise HTTPException(status_code=500, detail="No fue posible iniciar llama-tts.")

        elapsed = round(time.perf_counter() - start, 2)
        if result.returncode != 0:
            output.unlink(missing_ok=True)
            combined = (result.stdout or "") + (result.stderr or "")
            if "OutOfDeviceMemory" in combined or "device memory allocation" in combined:
                raise HTTPException(status_code=507, detail="Vulkan se quedo sin VRAM. Mantener contexto 2048 y liberar GPU.")
            raise HTTPException(status_code=500, detail=f"llama-tts fallo con codigo {result.returncode}. Consulta el registro local.")

        try:
            with wave.open(str(output), "rb") as audio:
                duration = round(audio.getnframes() / audio.getframerate(), 2)
                hz = audio.getframerate()
        except (OSError, wave.Error, ZeroDivisionError):
            output.unlink(missing_ok=True)
            raise HTTPException(status_code=500, detail="No se genero un WAV reproducible.")

        return {
            "ok": True, "filename": name, "url": "/api/audio/" + name,
            "duration_seconds": duration, "elapsed_seconds": elapsed,
            "audio_per_compute": round(duration / elapsed, 2) if elapsed else None,
            "sample_rate": hz, "voice_used": bool(voice_file),
        }
    finally:
        LOCK.release()


@app.get("/api/audio/{filename}")
def audio(filename: str) -> FileResponse:
    if not re.fullmatch(r"orbi_[a-f0-9]{16}\.wav", filename):
        raise HTTPException(status_code=404, detail="Audio no encontrado.")
    path = OUTPUTS / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Audio no encontrado.")
    return FileResponse(path, media_type="audio/wav", filename=filename)
