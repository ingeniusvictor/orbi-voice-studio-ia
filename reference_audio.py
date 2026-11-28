"""Local reference import for OV-02. Never changes the source recording."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave
import numpy as np

MIN_SECONDS = 2
MAX_SECONDS = 12
RATE = 24000

def _read_pcm(path):
    with wave.open(str(path), "rb") as f:
        hz, channels, width = f.getframerate(), f.getnchannels(), f.getsampwidth()
        if width != 2 or channels not in (1, 2):
            raise wave.Error("No es PCM16 mono/estereo")
        frames = f.getnframes()
        duration = frames / hz
        if not MIN_SECONDS <= duration <= MAX_SECONDS:
            raise ValueError(f"La referencia dura {duration:.2f} s; debe durar 2-12 s. Seleccione un fragmento y transcribalo literalmente.")
        raw = f.readframes(frames)
        if len(raw) != frames * channels * width:
            raise ValueError("El WAV esta incompleto o danado.")
    return np.frombuffer(raw, dtype="<i2").astype(np.float32).reshape(-1, channels).mean(axis=1) / 32768.0, hz

def read_reference(path):
    """Preserve valid PCM16; decode other local formats by content, not extension."""
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError("Archivo de referencia no encontrado.")
    try:
        return _read_pcm(path)
    except (wave.Error, EOFError):
        pass
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("Formato no PCM16. Instale FFmpeg y agreguelo al PATH.")
    with tempfile.TemporaryDirectory(prefix="orbi-ref-") as folder:
        out = Path(folder) / "reference.wav"
        # Decode a little beyond the supported duration to reject, not silently cut, long audio.
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-protocol_whitelist", "file,pipe", "-i", str(path),
            "-map", "0:a:0", "-vn", "-sn", "-dn", "-t", "12.1",
            "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", str(out),
        ]
        try:
            result = subprocess.run(command, capture_output=True, timeout=60,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("No se pudo ejecutar FFmpeg o la conversion excedio 60 s.") from exc
        if result.returncode or not out.is_file():
            raise ValueError("No se pudo leer el audio. Archivo danado, protegido, sin pista de audio o formato no compatible.")
        try:
            return _read_pcm(out)
        except (wave.Error, EOFError) as exc:
            raise ValueError("FFmpeg no produjo un WAV PCM16 valido.") from exc

def inspect_reference(path):
    samples, hz = read_reference(path)
    return {"duration_seconds": round(len(samples) / hz, 3), "sample_rate": hz,
            "channels": 1, "valid": True}
