# MVP-002 — Biblioteca de voces local (por validar en ASUS)

## Necesidad que resolvemos

La versión 0.1 mostraba `Narrador1` porque se había creado en el laboratorio de referencia, pero no permitía registrar nuevas voces desde la interfaz propia ORBI. MVP-002 incorpora la creación de voces en ORBI.

## Implementación

- En la interfaz local aparece **«+ Crear otra voz»**.
- Registrar un nombre descriptivo.
- **Grabar** desde el micrófono del navegador Chrome (compatible con `127.0.0.1`), con botón para detener.
- O **subir** WAV, MP3, M4A, OGG, WEBM o FLAC.
- Muestras recomendadas: 10–15 segundos de voz clara, una sola persona, sin música.
- Límite de almacenamiento de carga: 20 MB; la duración WAV validada por servidor debe ser entre 5 y 18 s.
- Declaración de autorización de la persona antes de guardar el audio.
- FFmpeg normaliza la muestra a PCM WAV mono 24 kHz y **descarta el archivo original temporal**.
- Las voces creadas se guardan exclusivamente en `C:\ORBI\ORBI-VOICE-STUDIO-IA\data\voces\orbi_<id>`; esta carpeta figura en `.gitignore`.
- La voz nueva aparece inmediatamente en el selector y se usa con el perfil ASUS comprobado (Vulkan0, Q4_K_M, contexto 2048, vocoder Q8_0).
- Posibilidad de borrar voces creadas por ORBI. Las muestras antiguas en el laboratorio de referencia se mantienen disponibles en solo lectura.

## Cómo actualizar la ASUS

En PowerShell donde corre ORBI, detener con `Ctrl+C` y después:

```powershell
Set-Location C:\ORBI\ORBI-VOICE-STUDIO-IA
git pull --ff-only origin feat/orbi-voice-mvp-qwen3tts-20261127
powershell -NoProfile -ExecutionPolicy Bypass -File .\INICIAR-ORBI.ps1
```

Chrome: abrir `http://127.0.0.1:8091` y hacer `Ctrl+F5` para cargar el nuevo JavaScript.

## Criterios QA-004 (pendientes de usuario)

1. Abre interfaz y aparece **«+ Crear otra voz»**.
2. Permite acceso al micrófono de Chrome cuando corresponde.
3. Grabación de 10-15 s; muestra escuchable en vista previa.
4. No permite guardar sin nombre, archivo o consentimiento.
5. Guardar muestra autorizada, obtener selección nueva sin reiniciar.
6. Generar WAV con voz creada, reproducir, escuchar inteligibilidad y fidelidad.
7. Las voces originales (Narrador1) siguen accesibles.
8. Cerrar e iniciar ORBI; voz nueva persiste.
9. La carpeta `data/` y los audios no aparecen en `git status`.
10. Eliminar la voz ORBI solo cuando la prueba esté completamente terminada.

**Estado:** código escrito en rama experimental. **No probado todavía en la ASUS.** No fusionar a `main` hasta validación.

## Seguridad y privacidad

Una muestra vocal puede identificar a una persona. Usar solamente grabaciones de la propia persona o con su autorización expresa. Los archivos permanecen locales; no se envían al servidor de GitHub ni a servicios de síntesis externos. Las rutas de gestión y subida verifican su origen local. El cliente puede borrar muestras nuevas de ORBI.
