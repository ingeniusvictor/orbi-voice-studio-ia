# QA-002 — Clonación con Narrador1 en ASUS (2026-11-27)

**Resultado de ejecución:** PASS para generación de WAV con muestra de referencia. **Fidelidad de la voz: pendiente de evaluación humana.**

## Entorno
- ASUS; NVIDIA GeForce GTX 1650 Ti, 4 GB VRAM.
- `llama-tts` build 12648, Vulkan0.
- Qwen3-TTS 1.7B Base Q4_K_M y vocoder Q8_0.
- Contexto `-c 2048`, `-n 120`, `-ngl 99 --device Vulkan0 -mmdev Vulkan0`.
- Muestra seleccionada: Narrador1 (14,28 s según captura anterior; no incluida aquí).

## Evidencia textual de ejecución
- Salida: `C:\ORBI\ORBI-VOICE-STUDIO-IA\salidas\qa002_clonacion_20261127_222311.wav`.
- Proceso: código de salida `0`.
- Duración total de proceso (PowerShell): **8,28 s**.
- Audio WAV generado (FFprobe): **4,96 s**, 24.000 Hz.
- Timings internos llama.cpp:
  - Prompt eval: **0,17 s**.
  - Generación: **3,38 s**.
  - Vocoder: **0,47 s**.
  - Total interno: **4,01 s**.
- Rendimiento interno: **1,24× tiempo real** (4,96 s audio / 4,01 s proceso).
- Rendimiento extremo a extremo: **0,60× tiempo real** (4,96 s audio / 8,28 s ejecución).
- En el registro aparecen advertencias no fatales sobre el tokenizador y el estado experimental de la entrada de audio; no fueron errores de terminación.

## Limitaciones
- Una sola ejecución; no establece rendimiento estadístico.
- La fidelidad a Narrador1, naturalidad, inteligibilidad y continuidad aún requieren escuchar y calificar el audio generado.
- No hay medición confirmada de pico de VRAM; solo que la ejecución se completó.
- No demuestra latencia conversacional ni audio en streaming.
- No se suben la grabación, el WAV generado ni perfiles biométricos a GitHub.

## Decisión
Proseguir al desarrollo de un proveedor propio ORBI Qwen3-TTS usando binario llama.cpp y los pesos externos; conservar `-c 2048` como perfil inicial ASUS, con opción de ajustar el contexto y la asignación CPU/GPU.
