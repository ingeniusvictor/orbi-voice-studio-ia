"""ORBI independent, local GGUF parity lab. Python 3.9+, no pip dependencies."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
import wave
import webbrowser

RELEASE = "0.6.1"
INSTALLER = "VoiceStudio-0.6.1-win-x64.exe"
INSTALLER_HASH = "2c56871905b4a163a348ed244fc6dd0c3ba5fb8bdefc588f66d4260ae145ae8b"
REPO = "Serveurperso/OmniVoice-GGUF"
REV = "361609388ae572a820d085185bbbe2a2aac4b30e"
RUNTIME = "omnivoice-tts-windows-x86_64.exe"
ROOT = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ORBI" / "Voice" / "OV03-GGUF"
TEXT = "Hoy estamos probando una voz natural, clara y fluida, directamente desde nuestra computadora."
LICENSE_URL = "https://huggingface.co/Serveurperso/OmniVoice-GGUF/blob/" + REV + "/README.md"

def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def fetch(url, dest, expected, size=None):
    if not re.fullmatch(r"[0-9a-f]{64}", expected.lower()):
        raise ValueError("SHA256 no valido")
    if dest.is_file() and (size is None or dest.stat().st_size == size) and sha(dest) == expected.lower():
        return dest
    if dest.exists():
        raise RuntimeError("Archivo existente no coincide; revisalo manualmente: " + str(dest))
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + ".part")
    print("Descargando", dest.name, flush=True)
    try:
        with urllib.request.urlopen(url, timeout=60) as response, temp.open("wb") as out:
            count = 0
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                count += len(block)
                if size is not None and count > size:
                    raise RuntimeError("Descarga excede tamano esperado")
                out.write(block)
                if count % (32 * 1024 * 1024) < len(block):
                    print("  %.0f MiB" % (count / 1048576), flush=True)
        if (size is not None and temp.stat().st_size != size) or sha(temp) != expected.lower():
            raise RuntimeError("Descarga no coincide con SHA256/tamano")
        temp.replace(dest)
    finally:
        if temp.exists():
            temp.unlink()
    return dest

def verify_runtime(directory):
    directory = Path(directory).resolve()
    exe = directory / RUNTIME
    manifest = directory / "checksums.sha256"
    entries = {}
    for line in manifest.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if match:
            entries[Path(match[2]).name] = match[1].lower()
    required = [exe] + sorted(directory.glob("ggml*.dll")) + sorted(directory.glob("libggml*.dll"))
    if not any("vulkan" in p.name.lower() for p in required):
        raise RuntimeError("No hay modulo Vulkan")
    for p in required:
        if not p.is_file() or p.name not in entries or sha(p) != entries[p.name]:
            raise RuntimeError("Binario no verificado: " + p.name)
    return exe

def find_runtime():
    roots = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
             Path(os.environ.get("ProgramFiles", ""))]
    candidates = []
    for root in roots:
        for d in root.glob("*VoiceStudio*"):
            candidates.extend(d.glob("resources/bin/" + RUNTIME))
    return candidates[0].parent if candidates else None

def installer():
    exe = fetch("https://github.com/debpalash/VoiceStudio/releases/download/v" + RELEASE + "/" + INSTALLER,
                ROOT / "downloads" / INSTALLER, INSTALLER_HASH)
    print("Instalador oficial verificado, SIN firma digital. No desactives Defender.")
    print("Instalalo manualmente si decides confiar en el editor:", exe)
    os.startfile(str(exe.parent))

def model_metadata():
    url = "https://huggingface.co/api/models/" + REPO + "/revision/" + REV + "?blobs=true"
    with urllib.request.urlopen(url, timeout=60) as response:
        info = json.load(response)
    if info.get("sha") != REV:
        raise RuntimeError("Revision de modelos no verificada")
    return {x["rfilename"]: x for x in info.get("siblings", [])}

def weights(quant, metadata, offline=False):
    paths = []
    for role in ("base", "tokenizer"):
        name = "omnivoice-" + role + "-" + quant + ".gguf"
        item = metadata[name]
        lfs = item.get("lfs") or {}
        expected = lfs.get("sha256") or lfs.get("oid")
        size = lfs.get("size") or item.get("size")
        if not expected or not isinstance(size, int) or size <= 0:
            raise RuntimeError("Faltan metadatos SHA256 del modelo " + name)
        dest = ROOT / "models" / REV / name
        if offline and not (dest.is_file() and dest.stat().st_size == size and sha(dest) == expected.lower()):
            raise RuntimeError("Peso local ausente o no verificado: " + name)
        paths.append(fetch("https://huggingface.co/" + REPO + "/resolve/" + REV + "/" + name, dest, expected, size))
    return paths

def wav_info(p):
    with wave.open(str(p), "rb") as w:
        return dict(seconds=round(w.getnframes()/w.getframerate(), 4),
                    sample_rate=w.getframerate(), channels=w.getnchannels(),
                    bits=w.getsampwidth()*8)

def sample_gpu():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "--query-gpu=index,memory.used,memory.total,utilization.gpu,temperature.gpu",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=4, check=True)
        rows = [list(map(int, map(str.strip, line.split(",")))) for line in r.stdout.splitlines() if line.strip()]
        return rows[0] if len(rows) == 1 and len(rows[0]) == 5 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None

def benchmark(exe, base, codec, ref, transcript, text, quant, directory, run):
    output = directory / ("%s_%d.wav" % (quant, run))
    args = [str(exe), "--model", str(base), "--codec", str(codec), "-o", str(output),
            "--lang", "Spanish", "--steps", "32", "--seed", str(41 + run),
            "--ref-wav", str(ref), "--ref-text", str(transcript)]
    env = os.environ.copy()
    env.pop("GGML_BACKEND", None)  # native auto: verify actual adapter in log, no assumed GPU
    samples = []
    stop = threading.Event()
    baseline = sample_gpu()
    def monitor():
        while not stop.is_set():
            row = sample_gpu()
            if row:
                samples.append([round(time.monotonic()-started, 3)] + row)
            stop.wait(1)
    started = time.monotonic()
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    status = "failed"
    log = ""
    try:
        p = subprocess.run(args, input=text, text=True, encoding="utf-8", errors="replace",
                           capture_output=True, cwd=str(exe.parent), env=env, timeout=600)
        log = p.stdout + "\n" + p.stderr
        status = "ok" if p.returncode == 0 and output.is_file() else "failed"
    except subprocess.TimeoutExpired:
        status = "timeout"
    except OSError as e:
        log = str(e)
    finally:
        elapsed = time.monotonic() - started
        stop.set()
        thread.join(timeout=6)
    (directory / ("%s_%d_PRIVATE.log" % (quant, run))).write_text(log, encoding="utf-8")
    with (directory / ("%s_%d_GPU.csv" % (quant, run))).open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["seconds","gpu_index","used_MiB","total_MiB","util_percent","temp_C"])
        writer.writerows(samples)
    info = None
    if status == "ok":
        try:
            info = wav_info(output)
            if info["seconds"] <= 0:
                status = "failed"
        except (wave.Error, OSError, EOFError):
            status = "invalid_wav"
    peak = max((s[2] for s in samples), default=None)
    return dict(quant=quant, run=run, seed=41+run, steps=32, status=status,
                elapsed_seconds=round(elapsed,3), audio=info,
                rtf=round(elapsed/info["seconds"],3) if status=="ok" and info else None,
                baseline_MiB=baseline[1] if baseline else None, peak_total_MiB=peak,
                peak_delta_MiB=peak-baseline[1] if peak is not None and baseline else None,
                samples=len(samples), gpu_evidence="manual_log_review_required")


def create_comparator(template, destination, reference, directory, results):
    import base64
    def encode_wav(path):
        if path.stat().st_size > 32 * 1024 * 1024:
            raise RuntimeError("WAV supera el limite del comparador")
        wav_info(path)
        return "data:audio/wav;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    samples = []
    for result in results:
        if result["status"] != "ok":
            continue
        quant = result["quant"]
        role = {"Q8_0": "q8", "Q4_K_M": "q4"}[quant]
        path = directory / ("%s_%d.wav" % (quant, result["run"]))
        samples.append({"engine":role, "wav":encode_wav(path)})
    if not samples:
        return False
    html = template.read_text(encoding="utf-8")
    a = '<script id="preloaded" type="application/json">[]</script>'
    b = '<script id="preloaded-reference" type="application/json">null</script>'
    if html.count(a)!=1 or html.count(b)!=1:
        raise RuntimeError("Plantilla del comparador incompatible")
    html = html.replace(a, a.replace("[]",json.dumps(samples,separators=(",",":"))))
    html = html.replace(b, b.replace("null",json.dumps(encode_wav(reference))))
    destination.write_text(html,encoding="utf-8")
    return True

def open_comparator(directory, reference, results):
    candidates = [Path(__file__).with_name("ov03-compare.html"),
                  Path(__file__).resolve().parent.parent / "web" / "ov03-compare.html"]
    template = next((p for p in candidates if p.is_file()),None)
    if template is None:
        print("Comparador no instalado; resultados WAV/JSON conservados.")
        return
    output = directory / "ORBI_OV03_COMPARADOR_PRIVATE.html"
    if create_comparator(template,output,reference,directory,results):
        print("Comparador listo; HTML privado incluye audio. Comparte solo los JSON.")
        webbrowser.open(output.resolve().as_uri())

def self_test():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)/"test.wav"
        with wave.open(str(p),"wb") as w:
            w.setparams((1,2,24000,0,"NONE","not compressed"))
            w.writeframes(b"\x00\x00"*24000)
        assert wav_info(p)==dict(seconds=1.0,sample_rate=24000,channels=1,bits=16)
        assert len(sha(p))==64
        d = Path(d)
        exe = d / RUNTIME
        dll = d / "ggml-vulkan.dll"
        exe.write_bytes(b"test exe"); dll.write_bytes(b"test library")
        (d / "checksums.sha256").write_text(sha(exe)+"  "+exe.name+"\n"+sha(dll)+"  "+dll.name+"\n")
        assert verify_runtime(d) == exe.resolve()
        dll.write_bytes(b"changed")
        try:
            verify_runtime(d)
        except RuntimeError:
            pass
        else:
            raise AssertionError("modified runtime accepted")
        template=d/"compare.html"
        template.write_text('<script id="preloaded" type="application/json">[]</script><script id="preloaded-reference" type="application/json">null</script>',encoding="utf-8")
        shutil.copyfile(p,d/"Q8_0_1.wav")
        dest=d/"private.html"
        assert create_comparator(template,dest,p,d,[{"status":"ok","quant":"Q8_0","run":1}])
        html=dest.read_text(encoding="utf-8")
        assert html.count("data:audio/wav;base64,")==2 and '"engine":"q8"' in html
    print("Self-test OK (WAV/SHA256/runtime tamper check/comparator). No inference tested.")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--both", action="store_true", help="also download/test Q4_K_M")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--offline", action="store_true", help="only cached verified weights; no downloads")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return
    if os.name!="nt":
        raise RuntimeError("Este laboratorio esta destinado a Windows")
    ROOT.mkdir(parents=True, exist_ok=True)
    print("ORBI OV-03 | GGUF local | no cambia ORBI ni Android")
    directory=args.bin_dir or find_runtime()
    if not directory:
        if args.offline:
            raise RuntimeError("Runtime no encontrado; modo offline no descarga.")
        if input("Runtime no encontrado. Descargar instalador oficial? Escribe SI: ").strip().upper()=="SI":
            installer()
        print("Tras instalar, vuelve a ejecutar. Si no se detecta usa --bin-dir con resources/bin.")
        return
    exe=verify_runtime(directory)
    print("Runtime y bibliotecas GGML verificados:", exe)
    print("Solo I+D/no comercial. Lee los terminos de pesos y codec:", LICENSE_URL)
    if not args.offline:
        webbrowser.open(LICENSE_URL)
    if input("Aceptas los terminos aplicables y tienes autorizacion de la voz? Escribe ACEPTO: ").strip()!="ACEPTO":
        return
    try:
        import tkinter as tk
        from tkinter import filedialog
        root=tk.Tk(); root.withdraw()
        selected=filedialog.askopenfilename(title="WAV exacto exportado por ORBI Android", filetypes=[("WAV","*.wav")])
        root.destroy()
    except Exception:
        selected=input("Ruta WAV de referencia: ").strip().strip('"')
    if not selected:
        return
    ref=Path(selected).resolve()
    info=wav_info(ref)
    if not 2 <= info["seconds"] <= 20 or info["bits"]!=16 or info["channels"]!=1:
        raise RuntimeError("Usa WAV mono PCM16 de 2 a 20 segundos")
    transcript=input("Transcripcion EXACTA de ese WAV: ").strip()
    if not transcript:
        raise RuntimeError("Falta transcripcion")
    text=input("Texto a generar [Enter = frase de prueba]: ").strip() or TEXT
    print("Cierra otros motores GPU (ORBI/VoiceStudio) para medir sin interferencias.")
    if input("Listo para preparar pesos y ejecutar localmente? SI: ").strip().upper()!="SI":
        return
    out=ROOT/"results"/time.strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=False)
    private=out/"reference_PRIVATE.txt"
    private.write_text(transcript, encoding="utf-8")
    (out/"target_PRIVATE.txt").write_text(text, encoding="utf-8")
    cache = ROOT / "models" / REV / "metadata.json"
    if args.offline:
        metadata = json.loads(cache.read_text(encoding="utf-8"))
    else:
        metadata = model_metadata()
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(metadata), encoding="utf-8")
    report=dict(schema=1, target_release=RELEASE, installed_release_not_verified=True, model_revision=REV, runtime_sha256=sha(exe),
                reference=info, reference_sha256=sha(ref), offline_requested=args.offline, results=[])
    for quant in (["Q8_0","Q4_K_M"] if args.both else ["Q8_0"]):
        base,codec=weights(quant, metadata, args.offline)
        for run in (1,2):
            result=benchmark(exe,base,codec,ref,private,text,quant,out,run)
            result["base_sha256"]=sha(base); result["codec_sha256"]=sha(codec)
            report["results"].append(result)
            (out/"ORBI_OV03_RESULTADO.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
            print(json.dumps(result,ensure_ascii=False),flush=True)
            if result["status"]!="ok":
                break
    print("Resultados locales:",out)
    print("Comparte solo ORBI_OV03_RESULTADO.json; logs y WAV son privados.")
    os.startfile(str(out))
    try:
        open_comparator(out,ref,report["results"])
    except (OSError,ValueError,RuntimeError,wave.Error) as e:
        print("No se pudo abrir comparador; WAV/JSON conservados:",e)

if __name__=="__main__":
    main()
