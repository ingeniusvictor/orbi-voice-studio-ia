"use strict";
(() => {
  const el = id => document.getElementById(id);
  const select = el("voice");
  const name = el("newVoiceName");
  const preview = el("voicePreview");
  const info = el("voiceInfo");
  const recordButton = el("recordVoice");
  const stopButton = el("stopVoice");
  const saveButton = el("saveVoice");
  const deleteButton = el("deleteVoice");
  const fileInput = el("newVoiceFile");
  const consent = el("voiceConsent");
  let recorder = null;
  let stream = null;
  let recordedBlob = null;
  let recordedName = "";
  let recordingStarted = 0;
  let interval = null;
  let previewObjectURL = null;

  const report = (message, isError = false) => {
    info.textContent = message;
    info.style.color = isError ? "#ffb6b6" : "#9fded3";
  };

  async function load(url, options) {
    const response = await fetch(url, options);
    let data;
    try { data = await response.json(); }
    catch (_) { throw new Error("Respuesta inesperada del servidor local."); }
    if (!response.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "Operacion no completada.");
    }
    return data;
  }

  async function refreshVoices(selectedId = select.value) {
    const voices = await load("/api/voices");
    select.replaceChildren(new Option("Voz predeterminada", ""));
    for (const item of voices) {
      const option = new Option(item.name + (item.id.startsWith("orbi_") ? " · ORBI" : " · Referencia"), item.id);
      select.add(option);
    }
    select.value = voices.some(v => v.id === selectedId) ? selectedId : "";
    deleteButton.hidden = !select.value.startsWith("orbi_");
    const progress = el("progress");
    if (progress) progress.textContent = voices.length + " voces locales disponibles";
  }

  window.orbiRefreshVoices = refreshVoices;

  const showPreview = (source) => {
    if (previewObjectURL) URL.revokeObjectURL(previewObjectURL);
    previewObjectURL = URL.createObjectURL(source);
    preview.src = previewObjectURL;
    preview.hidden = false;
  };

  const stopRecording = () => {
    if (recorder && recorder.state === "recording") recorder.stop();
  };

  el("toggleClone").addEventListener("click", () => {
    const open = el("cloneFields").hidden;
    el("cloneFields").hidden = !open;
    el("toggleClone").textContent = open ? "Cerrar" : "+ Crear otra voz";
  });

  select.addEventListener("change", () => {
    deleteButton.hidden = !select.value.startsWith("orbi_");
  });

  recordButton.addEventListener("click", async () => {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      report("El navegador no permite grabar audio. Puedes subir un archivo WAV, MP3 o M4A.", true);
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
      });
      const type = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus" : "";
      recorder = new MediaRecorder(stream, type ? { mimeType: type } : {});
      const pieces = [];
      recorder.ondataavailable = event => {
        if (event.data.size > 0) pieces.push(event.data);
      };
      recorder.onstop = () => {
        clearInterval(interval);
        stream?.getTracks().forEach(track => track.stop());
        stream = null;
        const duration = (Date.now() - recordingStarted) / 1000;
        const type = recorder.mimeType || "audio/webm";
        const ext = type.includes("ogg") ? ".ogg" : (type.includes("mp4") ? ".m4a" : ".webm");
        recordedBlob = new Blob(pieces, { type });
        recordedName = "grabacion-orbi" + ext;
        fileInput.value = "";
        recordButton.disabled = false;
        stopButton.disabled = true;
        if (duration < 5) {
          recordedBlob = null;
          report("Grabacion demasiado corta. Intenta una muestra de 5 a 15 segundos.", true);
        } else {
          showPreview(recordedBlob);
          report("Grabacion lista (" + duration.toFixed(1) + " s). Escuchala y guarda la nueva voz.");
        }
      };
      recorder.start(200);
      recordedBlob = null;
      recordingStarted = Date.now();
      recordButton.disabled = true;
      stopButton.disabled = false;
      report("Grabando... lee una frase natural durante 10 a 15 segundos.");
      interval = setInterval(() => {
        const seconds = ((Date.now() - recordingStarted) / 1000).toFixed(1);
        report("Grabando " + seconds + " s · Detener entre 5 y 15 segundos.");
        if (Number(seconds) >= 15) stopRecording();
      }, 250);
    } catch (error) {
      stream?.getTracks().forEach(track => track.stop());
      stream = null;
      recordButton.disabled = false;
      stopButton.disabled = true;
      report("No se pudo usar el microfono. Revisa el permiso de Chrome o usa Subir archivo.", true);
    }
  });

  stopButton.addEventListener("click", stopRecording);

  fileInput.addEventListener("change", () => {
    recordedBlob = null;
    const file = fileInput.files?.[0];
    if (!file) return;
    if (file.size > 20 * 1024 * 1024) {
      fileInput.value = "";
      report("El audio supera el limite de 20 MB.", true);
      return;
    }
    showPreview(file);
    report("Archivo seleccionado: " + file.name + ". Se validara su duracion al guardar.");
  });

  saveButton.addEventListener("click", async () => {
    const cleanName = name.value.trim();
    if (!cleanName || cleanName.length > 80) {
      report("Escribe un nombre de entre 1 y 80 caracteres para la voz.", true);
      name.focus();
      return;
    }
    if (!consent.checked) {
      report("Confirma primero que la persona autorizo el uso de su voz.", true);
      return;
    }
    const file = fileInput.files?.[0] || (recordedBlob ? new File([recordedBlob], recordedName, { type: recordedBlob.type }) : null);
    if (!file) {
      report("Graba una muestra o selecciona un archivo de audio.", true);
      return;
    }
    const payload = new FormData();
    payload.append("nombre", cleanName);
    payload.append("consentimiento", "true");
    payload.append("audio", file, file.name);
    saveButton.disabled = true;
    report("Guardando voz localmente y normalizando el audio...");
    try {
      const newVoice = await load("/api/voices", { method: "POST", body: payload });
      await refreshVoices(newVoice.id);
      report("Voz " + newVoice.name + " guardada (" + newVoice.duration_seconds + " s). Ahora puedes generar audio con ella.");
      consent.checked = false;
      fileInput.value = "";
      recordedBlob = null;
      if (previewObjectURL) URL.revokeObjectURL(previewObjectURL);
      previewObjectURL = null;
      preview.removeAttribute("src");
      preview.hidden = true;
    } catch (error) {
      report(error.message, true);
    } finally {
      saveButton.disabled = false;
    }
  });

  deleteButton.addEventListener("click", async () => {
    const voiceId = select.value;
    if (!voiceId.startsWith("orbi_")) return;
    const label = select.selectedOptions?.[0]?.textContent || voiceId;
    if (!confirm("¿Eliminar de este equipo la voz " + label + "? Esta accion no se puede deshacer.")) return;
    try {
      await load("/api/voices/" + encodeURIComponent(voiceId), { method: "DELETE" });
      await refreshVoices("");
      report("Voz eliminada del almacenamiento local de ORBI.");
    } catch (error) {
      report(error.message, true);
    }
  });

  refreshVoices().catch(error => report(error.message, true));
  window.addEventListener("beforeunload", () => {
    if (recorder?.state === "recording") recorder.stop();
    stream?.getTracks().forEach(track => track.stop());
    if (previewObjectURL) URL.revokeObjectURL(previewObjectURL);
  });
})();
