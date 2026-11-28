"""Local OmniVoice Studio: persistent reference profiles and quality comparison.
Launch only on 127.0.0.1, through scripts/INICIAR-OMNIVOICE.ps1.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import uuid

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from reference_audio import read_reference
from omnivoice_lab import missing, resample, write_wav

ROOT = Path(__file__).resolve().parent
PRIVATE = Path(os.environ.get("LOCALAPPDATA",str(Path.home()))) / "ORBI" / "Voice" / "OV02"
PROFILES = PRIVATE / "studio-voices"
JOBS = PRIVATE / "studio-jobs"
MODELS = PRIVATE / "models"
ASR = PRIVATE / "whisper-base"
ASR_PY = ROOT / ".venv-ov02-asr" / "Scripts" / "python.exe"
DEVICE = os.environ.get("ORBI_OMNI_DEVICE","cpu")
HOSTS = {"127.0.0.1:8092","localhost:8092"}
ORIGINS = {"http://"+h for h in HOSTS}
MAX_BYTES = 64*1024*1024
LOCK = threading.Lock()
POOL = ThreadPoolExecutor(max_workers=1)
app = FastAPI(title="ORBI Voice - OmniVoice",docs_url=None,redoc_url=None,openapi_url=None)

@app.middleware("http")
async def local_only(request: Request, call_next):
    from fastapi.responses import JSONResponse
    if request.headers.get("host") not in HOSTS:
        return JSONResponse({"detail":"Host local requerido."},status_code=403)
    if request.method not in ("GET","HEAD") and request.headers.get("origin") not in ORIGINS:
        return JSONResponse({"detail":"Origen local requerido."},status_code=403)
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="no-referrer"
    return response

def directory(base,identifier):
    if not re.fullmatch(r"[0-9a-f]{32}",identifier):
        raise HTTPException(404,"No encontrado.")
    path=base/identifier
    if not path.is_dir(): raise HTTPException(404,"No encontrado.")
    return path

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write_json(path,data):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    os.replace(tmp,path)

def new_profile(name,source,transcript=None):
    name=name.strip()
    if not name or len(name)>80: raise HTTPException(422,"Nombre de 1 a 80 caracteres.")
    samples,hz=read_reference(source)
    duration=len(samples)/hz
    PROFILES.mkdir(parents=True,exist_ok=True)
    key=uuid.uuid4().hex
    dest=PROFILES/key
    dest.mkdir()
    try:
        suffix=source.suffix.lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,8}",suffix): suffix=".audio"
        saved=dest/("reference"+suffix)
        shutil.copyfile(source,saved)
        write_wav(dest/"preview.wav",resample(samples,hz,24000))
        if transcript is None:
            if not ASR_PY.is_file(): raise RuntimeError("Whisper local no preparado.")
            result=subprocess.run([str(ASR_PY),str(ROOT/"reference_asr.py"),"--model",str(ASR),
                "--reference",str(saved),"--output",str(dest/"asr.txt")],capture_output=True,timeout=300)
            if result.returncode: raise RuntimeError("Whisper no pudo transcribir el audio.")
            transcript=(dest/"asr.txt").read_text(encoding="utf-8").strip()
        if not transcript.strip() or len(transcript)>2000: raise ValueError("Transcripcion vacia o demasiado larga.")
        profile={"id":key,"name":name,"reference":saved.name,"duration":duration,
                 "transcript":transcript.strip(),"authorized":True}
        write_json(dest/"profile.json",profile)
        return profile
    except BaseException:
        shutil.rmtree(dest,ignore_errors=True)
        raise

@app.get("/")
def home():
    return FileResponse(ROOT/"web"/"omnivoice-studio.html",media_type="text/html")

@app.get("/api/status")
def status():
    return {"ready":not missing(MODELS),"device":DEVICE,
            "asr_ready":ASR_PY.is_file() and (ASR/"model.bin").is_file(),
            "resume":bool(os.environ.get("ORBI_RESUME_REF") and os.environ.get("ORBI_RESUME_RUN"))}

@app.get("/api/voices")
def voices():
    return [read_json(p) for p in sorted(PROFILES.glob("*/profile.json"))]

@app.post("/api/voices")
def import_voice(name: str=Form(...), consent: bool=Form(...), audio: UploadFile=File(...)):
    if not consent: raise HTTPException(400,"Se requiere autorizacion de la voz.")
    import tempfile
    suffix=Path(audio.filename or "").suffix
    if not re.fullmatch(r"\.[a-zA-Z0-9]{1,8}",suffix): suffix=".audio"
    try:
        with tempfile.TemporaryDirectory(prefix="orbi-studio-") as temp:
            source=Path(temp)/("input"+suffix)
            with source.open("wb") as f:
                n=0
                while chunk:=audio.file.read(1024*1024):
                    n+=len(chunk)
                    if n>MAX_BYTES: raise HTTPException(413,"Maximo 64 MB.")
                    f.write(chunk)
            return new_profile(name,source)
    except (ValueError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:
        raise HTTPException(422,str(exc)) from exc

class Resume(BaseModel):
    consent: bool
    name: str=Field(min_length=1,max_length=80)

@app.post("/api/resume")
def resume(payload: Resume):
    if not payload.consent: raise HTTPException(400,"Se requiere autorizacion.")
    ref=os.environ.get("ORBI_RESUME_REF")
    run=os.environ.get("ORBI_RESUME_RUN")
    if not ref or not run: raise HTTPException(404,"No hay prueba anterior configurada.")
    try:
        path=Path(run)
        # These local paths are set explicitly by the launcher, never by an HTTP request.
        transcript=(path/"ref.txt").read_text(encoding="utf-8-sig").strip()
        target=(path/"target.txt").read_text(encoding="utf-8-sig").strip()
        profile=new_profile(payload.name,Path(ref),transcript)
        return {"profile":profile,"target":target}
    except (ValueError,RuntimeError,OSError) as exc:
        raise HTTPException(422,str(exc)) from exc

@app.get("/api/voices/{identifier}/audio")
def voice_audio(identifier: str):
    d=directory(PROFILES,identifier)
    return FileResponse(d/"preview.wav",media_type="audio/wav")

class Edit(BaseModel):
    transcript: str=Field(min_length=1,max_length=2000)

@app.put("/api/voices/{identifier}")
def edit_voice(identifier: str,payload: Edit):
    d=directory(PROFILES,identifier)
    p=read_json(d/"profile.json")
    if not payload.transcript.strip(): raise HTTPException(422,"Transcripcion vacia.")
    p["transcript"]=payload.transcript.strip()
    write_json(d/"profile.json",p)
    return p

@app.delete("/api/voices/{identifier}")
def delete_voice(identifier: str):
    if not LOCK.acquire(blocking=False): raise HTTPException(409,"Hay una generacion en curso.")
    try:
        shutil.rmtree(directory(PROFILES,identifier))
    finally:
        LOCK.release()
    return {"ok":True}

class Generate(BaseModel):
    voice_id: str
    text: str=Field(min_length=1,max_length=350)
    steps: list[int]=Field(min_length=1,max_length=4)
    consent: bool
    research: bool

def worker(d,source,steps):
    try:
        with (d/"progress.log").open("w",encoding="utf-8") as log:
            result=subprocess.run([sys.executable,"-u",str(ROOT/"omnivoice_quality.py"),
                "--models",str(MODELS),"--reference",str(source),"--transcript",str(d/"ref.txt"),
                "--text",str(d/"target.txt"),"--output",str(d/"audio"),"--device",DEVICE,
                "--steps",*map(str,steps),"--consent","--accept-research-license"],
                stdout=log,stderr=subprocess.STDOUT,timeout=7200,env={**os.environ,"PYTHONUTF8":"1"})
        write_json(d/"state.json",{"state":"done" if result.returncode==0 else "error",
                                  "message":"" if result.returncode==0 else "La inferencia fallo. Revisa el registro local."})
    except Exception as exc:
        write_json(d/"state.json",{"state":"error","message":str(exc)})
    finally:
        LOCK.release()

@app.post("/api/generate")
def generate(payload: Generate):
    if not payload.consent or not payload.research: raise HTTPException(400,"Confirma autorizacion y uso I+D.")
    if not payload.text.strip(): raise HTTPException(422,"Escribe un texto.")
    if len(set(payload.steps))!=len(payload.steps) or any(s not in (4,8,16,32) for s in payload.steps):
        raise HTTPException(422,"Perfiles invalidos.")
    if missing(MODELS): raise HTTPException(503,"Faltan modelos OmniVoice.")
    if not LOCK.acquire(blocking=False): raise HTTPException(409,"Ya hay una generacion en curso.")
    try:
        p=directory(PROFILES,payload.voice_id)
        profile=read_json(p/"profile.json")
        if not profile.get("authorized"): raise HTTPException(403,"Voz no autorizada.")
        key=uuid.uuid4().hex
        d=JOBS/key
        d.mkdir(parents=True)
        (d/"ref.txt").write_text(profile["transcript"],encoding="utf-8")
        (d/"target.txt").write_text(payload.text.strip(),encoding="utf-8")
        write_json(d/"state.json",{"state":"running","message":""})
        POOL.submit(worker,d,p/profile["reference"],payload.steps)
        return {"id":key}
    except BaseException:
        LOCK.release()
        raise

@app.get("/api/jobs/{identifier}")
def job(identifier: str):
    d=directory(JOBS,identifier)
    state=read_json(d/"state.json")
    try:
        report=read_json(d/"audio"/"metrics.json")
    except (OSError,ValueError):
        report={}
    log=d/"progress.log"
    if log.is_file():
        with log.open("rb") as f:
            f.seek(max(0,log.stat().st_size-6000))
            state["progress"]=f.read().decode("utf-8",errors="replace").splitlines()[-12:]
    return {**state,"report":report}

@app.get("/api/jobs/{identifier}/audio/{step}")
def result_audio(identifier: str,step: int):
    if step not in (4,8,16,32): raise HTTPException(404,"No encontrado.")
    d=directory(JOBS,identifier)
    path=d/"audio"/f"pasos-{step}.wav"
    if not path.is_file(): raise HTTPException(404,"No encontrado.")
    return FileResponse(path,media_type="audio/wav")
