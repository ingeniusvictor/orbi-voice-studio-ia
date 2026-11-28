# QA-001 — Qwen3-TTS en ASUS / síntesis GPU

## Evidencia comunicada

- PC: ASUS con NVIDIA GeForce GTX 1650 Ti, 4096 MiB de VRAM.
- `nvidia-smi`: controlador 617.42 (según diagnóstico de usuario).
- `llama-tts --version`: `1.0.0-dev (build 12648, commit 44d50873b)`.
- `llama-tts --list-devices`: `Vulkan0` NVIDIA GTX 1650 Ti; `Vulkan1` Intel UHD.
- Entorno Python aislado: `C:\ORBI\REFERENCIAS\Clonar-voz\.venv` (Python 3.12.10).
- Modelo Q4_K_M (988 MiB reportados) y vocoder Q8_0 (425,7 MiB reportados).
- Primera prueba en UI de referencia, configuración automática: **falló por** `ggml_vulkan: ErrorOutOfDeviceMemory` al reservar ~876 MiB.
- Prueba posterior directamente con CLI, `-c 2048 -n 120 -ngl 99 --device Vulkan0 -mmdev Vulkan0`: el usuario confirmó **WAV generado y audio audible sin problemas**.
- La frase utilizada en la prueba exitosa fue «Victoria increible para el equipo de REM.»
- **Medición QA-001 confirmada:** código de salida `0`, tiempo de ejecución total `22,34 s`, duración del WAV según FFprobe `2,480000 s`; razón ejecución/audio `9,01×` (equivalente a aproximadamente `0,111×` tiempo real).
- Audio reproducido y calificado por el usuario como audible y sin problemas. La ejecución incluye arranque/carga inicial; aún no es una medición de inferencia en caliente.

## Ejemplo de invocación validada

Usar rutas locales, **no incorporar** modelos ni archivos WAV al repositorio:

```powershell
$ref = "C:\ORBI\REFERENCIAS\Clonar-voz"
$exe = "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe\llama-tts.exe"
& $exe -m "$ref\modelo\Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf" `
  -mm "$ref\modelo\mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf" `
  -p "Victoria increible para el equipo de REM." `
  --tts-lang es `
  -o "$ref\salidas\orbi_gpu_ctx2048.wav" `
  -c 2048 -n 120 -ngl 99 --device Vulkan0 -mmdev Vulkan0
```

## Qué **no** está validado

- Clonación por voz de referencia (muestra “Narrador1” de 14,28 s cargada en UI, pero no validada).
- Consumo máximo de VRAM y uso en ejecución medidos.
- Tiempo hasta el primer audio, latencia de inferencia sin carga inicial y repetibilidad en caliente; únicamente se ha medido el tiempo extremo a extremo de esta ejecución (22,34 s).
- Textos largos o ejecución simultánea con Ollama.
- Repetibilidad de la prueba y calidad con distintas frases.
- Interfaz y motor de ORBI Voice Studio IA: **aún no implementados**.

## Siguiente prueba

Realizar generación con voz de referencia **autorizada**, mantener `-c 2048` y medir tiempo total. No subir la muestra a GitHub ni incluirla en logs. Si falla por VRAM, analizar reparto CPU/GPU y uso de capas antes de cambiar modelo.
