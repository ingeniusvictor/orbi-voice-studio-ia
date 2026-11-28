# OV-01/02 — Recuperación Android y portabilidad Windows

## Baselines preservados
- Android: ingeniusvictor/orbi-omnivoice-android (commit f4538bd3a6320299b15eef427630fca0e8885834), v0.10.1. No se modifica.
- Windows: rama feat/orbi-voice-mvp-qwen3tts-20261127, no main. Se conserva MVP, biblioteca, API, experimentos ICL y QA. La clonación femenina reportada en QA-005 no demuestra identidad vocal.
- Esta rama añade un laboratorio separado, no altera main.py ni sustituye Qwen3-TTS. No se declara producto integrado.

## Fuente técnica
Código Android: app/src/main/java/com/orbiecosystem/omnivoice/OmniVoiceEngine.kt, ModelCatalog.kt, RuleDurationEstimator.kt, AudioPostProcessor.kt y WavIO.kt. El motor usa WAV PCM16, referencia 2–12 s, resample lineal 24/16 kHz, Higgs acústico/semántico/cuantizador, 8 codebooks, máscara 1024, LLM bidireccional INT4, atención booleana 4D, CFG cond/uncond serializado y decodificación 24 kHz. El texto de referencia literal se concatena con el objetivo. Se portan selección iterativa de slots, duración y limpieza final; NumPy y RNG difieren de Kotlin, por lo que no se exige igualdad bit a bit.

El catálogo conserva rutas y tamaños mínimos de Android, incluida la variante bidireccional externa. Las descargas son explícitas, desde las mismas URLs no fijadas a revisión; local-sha256.json registra huellas de los archivos recibidos, no prueba identidad con la APK ni autenticidad upstream. Si hay un pack Android verificablemente idéntico, copiarlo localmente con sus subdirectorios y preferirlo. No redistribuir modelos ni grabaciones. Uso I+D/no comercial de los pesos OmniVoice hasta aclarar licencias, incluidas conversiones. Revisar:
- https://huggingface.co/onnx-community/OmniVoice-Onnx
- https://huggingface.co/prskid1000/OmniVoice-Onnx-bidirectional

## HP — primera prueba
PowerShell normal, en la raíz de esta rama:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\OV-02-HP.ps1 -Download -Clone
```
Instala dependencias en entorno separado, ejecuta pruebas unitarias y descarga modelos externos a %LOCALAPPDATA%\ORBI\Voice\OV02. Usa CPU primero para reproducir el camino de corrección del backbone Android. Se pide muestra WAV autorizada, transcripción literal y frase corta. Para repetir, omita -Download. Para probar CUDA después de un PASS CPU:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\OV-02-HP.ps1 -Device cuda -Clone
```
CUDA requiere bibliotecas compatibles con la versión instalada de ONNX Runtime GPU (CUDA/cuDNN). No se instalan automáticamente ni se asume compatibilidad por el driver. El proveedor CUDA listado no prueba que todos los operadores se ejecuten en GPU. Si CUDA no se inicia, se informa error. No modificar entornos Qwen ni LUMIA.

## QA real
En Android 0.10.1, verificar modelos, modo avión, misma muestra y texto, pasos 8 si están disponibles, anotar duración, latencia y escuchar WAV. Preferir muestra 5–8 s; para comparar Qwen usar exactamente la misma referencia autorizada. En Windows conservar WAV y resultados en LOCALAPPDATA; no subirlos. Medir similitud, inteligibilidad, naturalidad y final de frase; comparar al menos 3 repeticiones con textos cortos. Medir VRAM en prueba CUDA separada con nvidia-smi. No prometer aceleración ni equivalencia de audio sin evidencia. Pruebas unitarias incluidas, no ejecutadas por el autor en HP.

## Próximo hito
Solo después de PASS de clonación y calidad, extraer proveedor común, persistir transcripción editable y consentimientos locales, añadir selección de motor en UI existente y pruebas de regresión Qwen. ASR local Whisper se recuperará en fase posterior; ahora transcripción manual literal. No fusionar main hasta validación física. Android Mobile se moderniza después sin perder su applicationId ni datos.

## OV-02.1 — Importación de audio multiformato
El importador conserva PCM16 válido y usa FFmpeg local para otros formatos (MP3, M4A/AAC, FLAC, OGG, OPUS, WEBM, WMA y otros que el FFmpeg instalado pueda decodificar). Detecta el contenido, no la extensión; selecciona la primera pista de audio y convierte en un directorio temporal a PCM16 mono 24 kHz. Nunca modifica la fuente ni descarga audios externos. Se elimina la conversión temporal al terminar la lectura. El script comprueba la referencia antes de solicitar transcripción; admite ACEPTO y SI sin distinguir mayúsculas. Se rechazan referencias de menos de 2 o más de 12 segundos, sin truncarlas silenciosamente (la decodificación para comprobar el límite se acota a 12,1 s). No se verifica todavía la calidad perceptual ni se segmentan textos largos. Las seis pruebas originales pasaron en HP según registro del usuario; las seis pruebas nuevas de importación requieren ejecución local. Los tests comprimidos requieren un FFmpeg con los codificadores indicados. No hay cambios en Qwen, APK ni UI.

## OV-02.2 — Referencias largas
Se amplía la importación a 2–60 segundos (el límite de OV-02.1 queda reemplazado). Para audios de más de 12 s el asistente solicita inicio y duración de un fragmento de 2–12 s, propone 0 y 8 s, genera un WAV local y lo reproduce para aceptar o repetir la selección. Transcribir solo las palabras del fragmento aceptado. No se recorta ni modifica el original. La inferencia sigue limitada a 12 s de referencia y 8 s de salida; no se afirma soporte neuronal para una referencia de 60 s completa. La lectura comprimida se limita a 60,1 s para detectar archivos fuera de rango. Pruebas añadidas para WAV 34, 36, 40 y 60 s, OGG 36 s, selección y límites; pendientes de ejecución en el HP. Whisper y selección automática por calidad quedan pendientes. No cambia la interfaz web ni los motores de inferencia.

## OV-02.3 — Referencia completa y transcripción automática
Sustituye el flujo obligatorio de selección OV-02.2. Se admite audio completo de 2–60 s, sin recortar ni modificar la fuente. Whisper Base multilingüe (faster-whisper/CTranslate2, CPU INT8, idioma español) transcribe localmente todo el audio y permite aceptar con Enter o corregir opcionalmente. La primera ejecución prepara un entorno ASR separado y descarga los pesos Systran/faster-whisper-base a LOCALAPPDATA; no se suben grabaciones y las inferencias siguientes usan el modelo local. La inferencia OmniVoice para referencias superiores a 12 s es experimental: se permite la secuencia completa con límite preventivo de 2400 tokens/frames; no hay garantía de memoria, compatibilidad ONNX ni calidad vocal hasta validarlo en el HP. No se recorta automáticamente si falla. El modo opcional de extracción sigue disponible por CLI. La salida continúa limitada a 8 s; usar una frase corta. Se conservan pesos OmniVoice, entornos, licencia I+D, código Android y Qwen3-TTS. Tests de lectura y ASR simulado actualizados, pendientes de ejecución en el HP.

## OV-02.4 — Corrección Higgs y segmentación de salida
QA HP: referencia OGG completa de 16,43 s, Whisper local y corrección manual operativos, siete sesiones CPU cargadas. El cuantizador real devolvió shape (8,1,411); la comprobación Python errónea esperaba (1,8,T). Se normalizan ambas variantes a (8,T), conservando el orden de codebooks y validando rango de códigos. Se añade segmentación automática del texto según duración estimada (hasta 8 s por segmento), reutilizando una única referencia codificada, con pausas de 120 ms entre segmentos y WAV unificado. La continuidad, pronunciación y fidelidad aún requieren prueba auditiva real. No se alteran los archivos fuente, pesos, ASR, ni Qwen. Tests de regresión sintéticos añadidos; ejecución en HP pendiente. No se sube la transcripción ni la grabación del usuario.

## QA-OV02-001 — Primera clonación funcional (HP, 28-11-2026)
El usuario confirmó después de OV-02.4: «SALIO MUCHO MEJOR NO EXACTA SI MAS PARECIDA». Resultado funcional y perceptual preliminar positivo, identidad vocal no exacta. Ruta CPU, referencia OGG de 16,43 s completa, transcripción Whisper corregida por el usuario en la prueba anterior, pasos 8 según procedimiento de repetición. No se dispone de métricas finales, WAV ni comparación auditiva independiente; no declarar superioridad objetiva sobre Qwen o Android. No se versionan datos vocales. Próximo ensayo controlado: misma referencia, transcripción, texto y semilla, comparar 8/16/32 pasos, registrar tiempo y similitud percibida antes de cambiar de backend. Mantener OV-02.4 como baseline; CUDA pendiente.
