"""Local reference import for OV-02. Never changes the source recording."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave
import numpy as np

MIN_SECONDS = 2
MAX_SECONDS = 12
MAX_IMPORT_SECONDS = 60
RATE = 24000

def _read_pcm(path, max_seconds):
    with wave.open(str(path), "rb") as f:
        hz, channels, width = f.getframerate(), f.getnchannels(), f.getsampwidth()
        if width != 2 or channels not in (1, 2):
            raise wave.Error("No es PCM16 mono/estereo")
        frames = f.getnframes()
        duration = frames / hz
        if not MIN_SECONDS <= duration <= max_seconds:
            raise ValueError(f"Duracion de audio fuera del intervalo 2-{max_seconds} s ({duration:.2f} s medidos; la lectura de archivos largos se limita a 60.1 s).")
        raw = f.readframes(frames)
        if len(raw) != frames * channels * width:
            raise ValueError("El WAV esta incompleto o danado.")
    return np.frombuffer(raw, dtype="<i2").astype(np.float32).reshape(-1, channels).mean(axis=1) / 32768.0, hz

def read_source(path):
    """Preserve valid PCM16; decode other local formats by content, not extension."""
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError("Archivo de referencia no encontrado.")
    try:
        return _read_pcm(path, MAX_IMPORT_SECONDS)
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
            "-map", "0:a:0", "-vn", "-sn", "-dn", "-t", "60.1",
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
            return _read_pcm(out, MAX_IMPORT_SECONDS)
        except (wave.Error, EOFError) as exc:
            raise ValueError("FFmpeg no produjo un WAV PCM16 valido.") from exc

def read_reference(path):
    samples, hz = read_source(path)
    if len(samples) > MAX_SECONDS * hz:
        raise ValueError("Referencia de clonacion: 2-12 s. Prepare primero un fragmento.")
    return samples, hz

def inspect_reference(path):
    samples, hz = read_source(path)
    return {"duration_seconds": round(len(samples) / hz, 6), "sample_rate": hz,
            "channels": 1, "valid": True, "needs_selection": len(samples) > MAX_SECONDS * hz}

def prepare_reference(path, output, start=0., duration=8.):
    import math
    source, output = Path(path), Path(output)
    if source.resolve() == output.resolve() or output.exists() or output.suffix.lower() != ".wav":
        raise ValueError("La salida debe ser un WAV nuevo, distinto del original.")
    if not math.isfinite(start) or not math.isfinite(duration) or start < 0 or not MIN_SECONDS <= duration <= MAX_SECONDS:
        raise ValueError("Inicio no negativo y duracion 2-12 s.")
    samples, hz = read_source(source)
    i, n = round(start * hz), round(duration * hz)
    if i + n > len(samples):
        raise ValueError("El fragmento supera el final del audio.")
    x = samples[i:i+n]
    if hz != RATE:
        positions = np.arange(round(len(x)*RATE/hz), dtype=np.float64)*hz/RATE
        x = np.interp(positions, np.arange(len(x)), x)
    # No normalization or silence removal: preserve the selected spoken words.
    pcm = np.clip(np.rint(x * 32768), -32768, 32767).astype("<i2")
    with output.open("xb") as handle:
        with wave.open(handle, "wb") as f:
            f.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            f.writeframes(pcm.tobytes())
    return {"start_seconds": i/hz, "duration_seconds": len(pcm)/RATE,
            "sample_rate": RATE, "channels": 1}

