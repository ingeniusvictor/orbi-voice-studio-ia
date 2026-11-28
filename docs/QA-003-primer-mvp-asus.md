# QA-003 — Primer arranque real de la interfaz ORBI (ASUS)

**Evidencia del usuario:** captura de navegador mostrando `http://127.0.0.1:8091` y confirmación textual de pruebas realizadas con voz predeterminada y voz `Narrador1`.

## Confirmado

- Rama experimental: `feat/orbi-voice-mvp-qwen3tts-20261127`.
- Interfaz ORBI original servida desde FastAPI en `127.0.0.1:8091`.
- Etiqueta de estado: **Motor local disponible**.
- Proveedor mostrado: Qwen3-TTS GGUF / llama.cpp; GPU `Vulkan0`; contexto `2048`; cuantización `Q4_K_M`.
- Selector de voz incluye `Narrador1`; usuario informa haber probado tanto `Narrador1` como la voz predeterminada.
- Se muestra resultado **WAV generado correctamente**, reproductor HTML5 funcional en pantalla y enlace de descarga WAV.
- En la captura, el selector muestra `Narrador1`, y el resultado de sesión informa **7,37 s de proceso**, **6,72 s de audio**, factor audio/proceso **0,91×**.
- Audio y motor locales; no se copiaron pesos ni grabaciones al repositorio GitHub.

## Lo que todavía debe verificarse

- No existe valoración explícita de la calidad/fidelidad de ambas voces en el MVP propio. Preguntar al usuario.
- El factor 0,91× es de una sola ejecución visible e incluye overhead; no extrapolar a rendimiento sostenido o textos largos.
- No hay métricas de pico de VRAM, estabilidad tras reinicio ni análisis de sesiones prolongadas.
- El MVP permanece experimental y **no debe fusionarse a main aún**.
- El servidor no mantiene llama-tts residente entre generaciones; la mejora de warm model y cola requiere diseño y mediciones posteriores.

## Próximos pasos propuestos

1. Escuchar y valorar claridad/naturalidad/fidelidad de la voz predeterminada y Narrador1.
2. Agregar historial y panel de métricas reales; capturar registros sanitizados sin grabaciones ni texto sensible.
3. Optimizar arranque/carga de inferencia si las mediciones lo justifican.
4. Implementar segmentación segura de textos largos y pruebas automáticas.
5. Validar el MVP con una nueva ronda QA antes de fusionar la rama.
