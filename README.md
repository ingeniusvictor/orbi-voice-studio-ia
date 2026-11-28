# ORBI Voice Studio IA

Estudio de síntesis y clonación de voz con inteligencia artificial **local**, desarrollado como producto independiente de **ORBI Ecosystem**.

## Estado — fase 0, validación del motor

La primera **síntesis de voz en español** fue realizada en un laboratorio de referencia separado, con Qwen3-TTS 1.7B Q4_K_M y llama.cpp Vulkan sobre una ASUS con NVIDIA GTX 1650 Ti (4 GB de VRAM). El usuario confirmó que el audio se escuchó bien.

**Importante:** este repositorio es el proyecto limpio de ORBI Voice Studio IA. La síntesis comprobada corresponde al laboratorio externo `C:\ORBI\REFERENCIAS\Clonar-voz`, no a una aplicación ORBI ya implementada. La clonación de voz, UI propia, API propia y las pruebas de rendimiento siguen pendientes.

## Objetivos de desarrollo

1. Proveedor modular Qwen3-TTS / llama.cpp, con contexto configurable y detección de GPU.
2. Interfaz ORBI propia en español y ejecución 100 % local.
3. Síntesis y clonación de voces con autorización, biblioteca y exportación WAV.
4. Pruebas medibles de latencia, duración, VRAM y calidad de audio.
5. Añadir otros motores solo después de validarlos, sin dependencias de LUMIA.

## Perfil inicial ASUS (validado para una generación corta)

- GPU: GeForce GTX 1650 Ti 4 GB, identificador `Vulkan0`.
- llama.cpp `llama-tts`: build 12648.
- Modelo: Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf.
- Vocoder: mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf.
- Contexto: `-c 2048`.
- Descarga de capas: `-ngl 99 --device Vulkan0 -mmdev Vulkan0`.
- Salida WAV audible: **sí**, según prueba del usuario.
- Duración, latencia, consumo máximo de VRAM y clonación: **no medidos/pendientes**.

Véase [QA-001](docs/QA-001-asus-qwen3tts.md) para reproducibilidad y limitaciones.

## Privacidad y repositorios externos

- No subir grabaciones de referencia, perfiles biométricos, audios generados, claves, modelos GGUF ni entornos virtuales.
- Este repositorio es independiente de LUMIA, del proyecto antiguo de Codex y de la app Android `orbi-omnivoice-android`.
- Referencia técnica: [jceronch1/Clonar-voz](https://github.com/jceronch1/Clonar-voz), código bajo licencia MIT; al incorporar su código se conservará el aviso de copyright y licencia. Los pesos del modelo tienen licencia independiente.

## Próximos hitos

- Confirmar clonación local con una referencia autorizada.
- Implementar el proveedor Qwen3-TTS y UI propios en rama de desarrollo.
- Pruebas de regresión y primera versión estable reproducible.
