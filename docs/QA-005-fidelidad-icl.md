# QA-005 — Fidelidad de clonacion con transcripcion (ASUS)

## Incidencia

Tras crear una voz nueva con una grabacion de ~16 segundos de su esposa (con autorizacion), el usuario confirmo que ORBI genero audio en voz femenina, pero que **no se parecia a la persona de referencia**. No confundir genero de voz con identidad vocal reproducida.

## Diagnostico de codigo

La implementacion MVP-002 normaliza y guarda `referencia.wav`, pero no almacena una transcripcion `ref_text`. El proveedor siempre pasa `--tts-speaker-file` y no pasa `--tts-speaker-text`.

De acuerdo con la documentacion oficial:
- Qwen3-TTS Base ofrece speaker-only (menos fiel en algunos casos) e ICL, condicionado por audio y **transcripcion literal**.
- llama.cpp soporta `--tts-speaker-text` para Qwen3-TTS, pero el modo ICL requiere que el `mmproj` incorpore el codificador del speech tokenizer. Si falta, puede usar solo speaker embedding.
- La duracion ~16 s es compatible con el maximo documentado de 30 s para la referencia ICL.

Referencias:
- https://github.com/QwenLM/Qwen3-TTS
- https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal/tts.md

## Experimento reproducible (sin cambiar el MVP)

```powershell
Set-Location "C:\ORBI\ORBI-VOICE-STUDIO-IA"
git pull --ff-only origin feat/orbi-voice-mvp-qwen3tts-20261127
powershell -NoProfile -ExecutionPolicy Bypass -File ".\scripts\QA-005-comparar-clonacion.ps1"
```

El script presenta las nuevas voces ORBI, solicita autorizacion, abre el WAV original para escucharlo y pide la transcripcion exacta de la muestra. Despues genera el **mismo texto** dos veces con `-c 2048`, `Vulkan0`, `--seed 42`:

- A: `--tts-speaker-file`, sin transcripcion.
- B: `--tts-speaker-file` y `--tts-speaker-text`, candidato a ICL.

Se conservan WAV y registros **solo en la carpeta local ignorada `salidas/`**. Se comprueba si la version instalada de `llama-tts` ofrece `--tts-speaker-text`. No se actualiza ni reemplaza ningun GGUF, no se modifica la grabacion y no se suben audios a GitHub.

## Criterio de decision

1. ¿La voz de B se parece mas a la grabacion de la esposa que A?
2. ¿El log indica ICL real, degradacion a speaker embedding, error de memoria o parametro no reconocido?
3. ¿El archivo mmproj instalado incluye el codificador de voz? No asumirlo por nombre o tamano.
4. Si B mejora: incorporar al formulario ORBI la transcripcion opcional, verificacion de correspondencia y modo de clonacion.
5. Si no mejora: inspeccionar mmproj y disponibilidad de codificador ICL antes de cambiar el modelo o GPU. Considerar nuevo audio limpio y una referencia mejor. Evaluar calidad y no solo ejecucion exitosa.

**Estado:** script publicado, pendiente de prueba en la ASUS.
