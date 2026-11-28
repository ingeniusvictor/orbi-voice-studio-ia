# MVP 0.1 — Prototipo independiente de ORBI Voice Studio IA

Esta rama contiene **código propio, experimental y aún no probado en la ASUS**.

- Servidor local FastAPI en http://127.0.0.1:8091 (distinto del puerto 8080 de referencia).
- Interfaz ORBI original en `web/index.html`.
- Invocación directa de `llama-tts.exe` con perfil GPU que funcionó en la ASUS: Q4_K_M, vocoder Q8_0, Vulkan0, contexto 2048, `-n 120`.
- Lectura de voces preexistentes en `C:\ORBI\REFERENCIAS\Clonar-voz\voces` sin copiar código de la aplicación de referencia.
- WAV exportado en `C:\ORBI\ORBI-VOICE-STUDIO-IA\salidas`, carpeta ignorada por Git.
- Una sola generación a la vez para prevenir duplicación de VRAM. Texto limitado a 350 caracteres durante esta etapa.
- Sin conexión con LUMIA y sin servicios externos.

## Probar en ASUS

Primero detener cualquier generación anterior que esté consumiendo la NVIDIA. En PowerShell normal:

```powershell
Set-Location C:\ORBI\ORBI-VOICE-STUDIO-IA
git fetch origin
git switch -c feat/orbi-voice-mvp-qwen3tts-20261127 --track origin/feat/orbi-voice-mvp-qwen3tts-20261127
powershell -NoProfile -ExecutionPolicy Bypass -File .\INICIAR-ORBI.ps1
```

En una segunda ventana comprobar `http://127.0.0.1:8091/api/status` o abrir la web.

**No ejecutar `git merge` hacia `main` hasta verificar:**
1. Inicio correcto de interfaz y backend.
2. Generación sin referencia.
3. Generación con Narrador1 autorizada.
4. Duración WAV y rendimiento real.
5. Ausencia de subida a Git de muestras, WAV y modelos.

## Créditos y licencias

No hay código importado de la aplicación externa. Se utiliza un ejecutable `llama.cpp` y pesos Qwen3-TTS externos. La interfaz original se desarrolló como parte de ORBI. [Proyecto técnico de referencia de Jhoni Cerón](https://github.com/jceronch1/Clonar-voz), bajo MIT; conservar atribución si se copia su código en el futuro. Los pesos GGUF mantienen sus licencias propias.
