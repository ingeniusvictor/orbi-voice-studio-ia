"""Experimental desktop port of ORBI Android 0.10.1, f4538bd.
Run independently from Qwen3-TTS. No audio/model uploads.
"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import time
import unicodedata
import wave
import numpy as np
from reference_audio import read_reference, inspect_reference, prepare_reference

BASE = "https://huggingface.co/onnx-community/OmniVoice-Onnx/resolve/main/"
BIDIR = "https://huggingface.co/prskid1000/OmniVoice-Onnx-bidirectional/resolve/main/"
PACK = {
    "int4/audio_embeddings_encoder.onnx": 1000,
    "int4/audio_embeddings_encoder.onnx.data": 80_000_000,
    "int4/audio_heads_decoder.onnx": 4_000_000,
    "bidir_int4/llm_decoder.onnx": 100_000,
    "bidir_int4/llm_decoder.onnx.data": 250_000_000,
    "int4/tokenizer.json": 1_000_000,
    "audio_tokenizer/acoustic_encoder.onnx": 190_000_000,
    "audio_tokenizer/semantic_encoder.onnx": 400_000_000,
    "audio_tokenizer/quantizer_encoder.onnx": 10_000_000,
    "audio_tokenizer/higgs_decoder.onnx": 80_000_000,
}
MASK, NCB, VOCAB = 1024, 8, 1025

def missing(root):
    return [p for p,n in PACK.items() if not (root/p).is_file() or (root/p).stat().st_size < n]

def download(root):
    import urllib.request
    import hashlib
    for p in missing(root):
        dst = root/p
        dst.parent.mkdir(parents=True, exist_ok=True)
        part = dst.with_suffix(dst.suffix+".part")
        url = (BIDIR + p.replace("bidir_int4/", "int4/") if p.startswith("bidir_int4/") else BASE+p)
        print("Descargando", p, flush=True)
        with urllib.request.urlopen(url, timeout=120) as src, part.open("wb") as out:
            while block := src.read(1024*1024):
                out.write(block)
        if part.stat().st_size < PACK[p]:
            raise RuntimeError("Descarga incompleta: "+p)
        os.replace(part,dst)
    # Local fingerprint for reproducibility; not upstream authenticity verification.
    hashes = {}
    for p in PACK:
        h = hashlib.sha256()
        with (root/p).open("rb") as f:
            for block in iter(lambda:f.read(1024*1024),b""):
                h.update(block)
        hashes[p] = h.hexdigest()
    (root/"local-sha256.json").write_text(json.dumps(hashes,indent=2),encoding="utf-8")


def resample(x,hz,target):
    if hz == target: return x.copy()
    positions = np.arange(max(1,len(x)*target//hz),dtype=np.float64)*hz/target
    return np.interp(positions,np.arange(len(x)),x).astype(np.float32)

def weight(text):
    total = 0.0
    for c in text:
        cp = ord(c)
        cat = unicodedata.category(c)
        if c.isspace(): w = .2
        elif c.isdecimal(): w = 3.5
        elif cat.startswith("M"): w = 0
        elif cat[0] in "PS": w = .5
        elif 0x3040 <= cp <= 0x30ff: w = 2.2
        elif any(a<=cp<=b for a,b in [(0x1100,0x11ff),(0x3130,0x318f),(0xac00,0xd7af)]): w=2.5
        elif 0x3400<=cp<=0x9fff or 0xf900<=cp<=0xfaff or 0x1200<=cp<=0x137f or 0xa000<=cp<=0xa4cf: w=3.
        elif 0x590<=cp<=0x8ff or 0xfb50<=cp<=0xfdff or 0xfe70<=cp<=0xfeff or 0xe00<=cp<=0xe7f: w=1.5
        elif 0x900<=cp<=0xd7f or 0x1000<=cp<=0x109f or 0x1780<=cp<=0x179f: w=1.8
        else: w=1.
        total += w
    return max(total,.001)

def frames_for(text,ref_text,ref_frames,speed):
    if not text.strip() or not speed>0: raise ValueError("Texto/velocidad invalido")
    n=weight(text)/weight(ref_text)*ref_frames
    if n<50: n=50*(n/50)**(1/3)
    raw=max(1,int(n/speed))
    return max(20,min(200,raw)),raw

def normalize_higgs_codes(codes):
    # Android reads the flat buffer in codebook-major order; actual HP graph
    # returns [8,1,T], not [1,8,T]. Both layouts have identical ordering.
    codes=np.asarray(codes)
    if codes.ndim!=3 or codes.shape[:2] not in ((NCB,1),(1,NCB)) or codes.shape[2]<1:
        raise RuntimeError("Shape Higgs inesperado: "+str(codes.shape))
    if not np.issubdtype(codes.dtype,np.integer) or np.any(codes<0) or np.any(codes>=MASK):
        raise RuntimeError("Codigos Higgs fuera del vocabulario esperado")
    return np.ascontiguousarray(codes.reshape(NCB,-1),dtype=np.int64)

def split_target(text,ref_text,ref_frames,speed):
    # Split only when the duration estimator exceeds the 8-second window.
    # Prefer sentence or clause boundaries, otherwise split on whitespace.
    words=text.split()
    if not words: raise ValueError("Texto objetivo vacio")
    chunks=[]
    while words:
        n=0
        for i in range(1,len(words)+1):
            if frames_for(" ".join(words[:i]),ref_text,ref_frames,speed)[1]>200: break
            n=i
        if n==0: raise ValueError("Una palabra excede la ventana de generacion")
        if n<len(words):
            for i in range(n,max(0,n//2),-1):
                if words[i-1].endswith((".",",",";",":","?","!")):
                    n=i; break
        chunks.append(" ".join(words[:n]))
        words=words[n:]
    return chunks

def schedule(total,steps):
    t=np.linspace(0,1,steps+1,dtype=np.float32)
    t=.1*t/(1-.9*t)
    rem=total
    out=[]
    for i in range(steps):
        n=rem if i==steps-1 else min(rem,math.ceil(total*float(t[i+1]-t[i])))
        out.append(n); rem-=n
    return out

def logsoftmax(x):
    y=x-np.max(x,axis=-1,keepdims=True)
    return y-np.log(np.exp(y).sum(axis=-1,keepdims=True))

def resolve_slots(tokens,c,u,k,rng):
    guided=3*logsoftmax(c)-2*logsoftmax(u)
    guided=logsoftmax(guided)[...,:MASK]
    best=np.argmax(guided,axis=-1)
    score=np.max(guided,axis=-1)-np.arange(NCB)[:,None]*5
    score=score/5+rng.gumbel(size=tokens.shape)
    eligible=np.flatnonzero(tokens.ravel()==MASK)
    ordered=eligible[np.argsort(-score.ravel()[eligible],kind="stable")[:k]]
    tokens.ravel()[ordered]=best.ravel()[ordered]
    return len(ordered)

class Engine:
    def __init__(self,root,device):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        if missing(root): raise RuntimeError("Faltan modelos: "+", ".join(missing(root)))
        provider="CUDAExecutionProvider" if device=="cuda" else "CPUExecutionProvider"
        if device=="cuda" and hasattr(ort,"preload_dlls"):
            ort.preload_dlls()
        if provider not in ort.get_available_providers():
            raise RuntimeError("Proveedor no disponible: "+provider)
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=max(2,min(8,os.cpu_count() or 2))
        opts.inter_op_num_threads=1
        self.sessions={}
        for key,path in {
            "emb":"int4/audio_embeddings_encoder.onnx",
            "llm":"bidir_int4/llm_decoder.onnx",
            "head":"int4/audio_heads_decoder.onnx",
            "ac":"audio_tokenizer/acoustic_encoder.onnx",
            "sem":"audio_tokenizer/semantic_encoder.onnx",
            "quant":"audio_tokenizer/quantizer_encoder.onnx",
            "dec":"audio_tokenizer/higgs_decoder.onnx",
        }.items():
            # Keep the reference encoders and vocoder on CPU to conserve VRAM.
            # Only the repeatedly executed diffusion backbone requests CUDA.
            use_cuda=device=="cuda" and key in ("emb","llm","head")
            providers=[provider,"CPUExecutionProvider"] if use_cuda else ["CPUExecutionProvider"]
            s=ort.InferenceSession(str(root/path),sess_options=opts,providers=providers)
            if use_cuda and provider not in s.get_providers():
                raise RuntimeError("CUDA no iniciado en "+key)
            self.sessions[key]=s
            print(key,s.get_providers(),flush=True)
            if use_cuda: s.disable_fallback()
        if "attention_mask" not in {x.name for x in self.sessions["llm"].get_inputs()}:
            raise RuntimeError("Backbone incorrecto: falta attention_mask bidireccional")
        self.tok=Tokenizer.from_file(str(root/"int4/tokenizer.json"))
    def run(self,key,out,**feed):
        return self.sessions[key].run([out],feed)[0]
    def encode(self,x,hz):
        a=self.run("ac","acoustic_features",waveform_24k=resample(x,hz,24000)[None,None,:])
        s=self.run("sem","semantic_features",waveform_16k=resample(x,hz,16000)[None,:])
        t=min(a.shape[-1],s.shape[-1])
        if t<1: raise RuntimeError("Referencia sin frames")
        codes=self.run("quant","codes",acoustic_features=np.ascontiguousarray(a[...,:t]),semantic_features=np.ascontiguousarray(s[...,:t]))
        print("Higgs codes:",codes.shape,flush=True)
        return normalize_higgs_codes(codes)
    def backbone(self,ids,audio,attention):
        emb=self.run("emb","inputs_embeds",input_ids=ids[None,:,:],audio_mask=audio[None,:])
        hidden=self.run("llm","hidden_states",inputs_embeds=emb,attention_mask=attention[None,None,:,:])
        logits=self.run("head","logits",hidden_states=hidden)
        return logits.reshape(NCB,ids.shape[-1],VOCAB)
    def clone(self,x,hz,ref,text,steps,seconds,speed,seed):
        t0=time.perf_counter()
        prefix=self.encode(x,hz)
        ref_frames=prefix.shape[1]
        t1=time.perf_counter()
        chunks=split_target(text,ref,ref_frames,speed) if seconds is None else [text]
        if len(chunks)>1: print(f"Texto dividido automaticamente en {len(chunks)} segmentos",flush=True)
        parts=[]; results=[]
        for i,chunk in enumerate(chunks):
            print(f"Generacion {i+1}/{len(chunks)}",flush=True)
            y,stats=self.generate_segment(prefix,ref,chunk,steps,seconds,speed,seed+i)
            parts.append(postprocess(y)); results.append(stats)
        gap=np.zeros(2880,dtype=np.float32)
        joined=np.concatenate([p for i,y in enumerate(parts) for p in ([gap,y] if i else [y])])
        return joined,{"ref_frames":ref_frames,"frames":sum(s["frames"] for s in results),
                       "encode_s":t1-t0,"generation_s":sum(s["generation_s"] for s in results),
                       "decode_s":sum(s["decode_s"] for s in results),"segments":len(chunks)}

    def generate_segment(self,prefix,ref,text,steps,seconds,speed,seed):
        ref_frames=prefix.shape[1]
        t1=time.perf_counter()
        frames,raw=frames_for(text,ref,ref_frames,speed)
        if seconds is not None: frames=raw=int(seconds*25)
        if frames!=raw:
            print("AVISO: duracion limitada a 8 s o minimo de 0.8 s; use texto corto.",flush=True)
        if raw>200: raise ValueError("Texto demasiado largo para el piloto: divida en frases.")
        style="<|denoise|><|lang_start|>es<|lang_end|><|instruct_start|>None<|instruct_end|>"
        full=re.sub(r"[ \t]+"," ",re.sub(r"[\r\n]+"," ",ref.strip()+" "+text.strip()))
        prompt=np.array(self.tok.encode(style,add_special_tokens=False).ids+self.tok.encode("<|text_start|>"+full+"<|text_end|>",add_special_tokens=False).ids,dtype=np.int64)
        pn=len(prompt); start=pn+ref_frames; seq=start+frames
        print(f"Referencia completa: {ref_frames} frames; secuencia total: {seq}",flush=True)
        if seq>2400: raise ValueError("Secuencia demasiado grande para el piloto (2400 tokens/frames). Pruebe una referencia menor; no se recorta automaticamente.")
        cm=np.arange(seq)>=pn; um=np.arange(seq)<frames
        ca=np.ones((seq,seq),dtype=bool)
        ua=np.eye(seq,dtype=bool); ua[:frames,:frames]=True
        tokens=np.full((NCB,frames),MASK,dtype=np.int64)
        rng=np.random.default_rng(seed)
        for i,k in enumerate(schedule(NCB*frames,steps)):
            if not k: continue
            ci=np.full((NCB,seq),MASK,dtype=np.int64); ui=ci.copy()
            ci[:,:pn]=prompt; ci[:,pn:start]=prefix; ci[:,start:]=tokens; ui[:,:frames]=tokens
            c=self.backbone(ci,cm,ca)[:,start:,:]
            u=self.backbone(ui,um,ua)[:,:frames,:]
            resolve_slots(tokens,c,u,k,rng)
            print("Difusion",i+1,"/",steps,"pendientes",int((tokens==MASK).sum()),flush=True)
        if np.any(tokens==MASK): raise RuntimeError("Difusion incompleta")
        t2=time.perf_counter()
        y=self.run("dec","waveform_24k",codes=tokens[:,None,:]).reshape(-1)
        if not y.size or not np.isfinite(y).all(): raise RuntimeError("Audio invalido")
        return y,{"ref_frames":ref_frames,"frames":frames,"generation_s":t2-t1,"decode_s":time.perf_counter()-t2}

def postprocess(y,hz=24000):
    peak=float(np.abs(y).max())
    if peak<1e-5: return y.copy()
    active=np.flatnonzero(np.abs(y)>=max(.0025,peak*.018))
    if not len(active): return y.copy()
    first,last=int(active[0]),int(active[-1])
    for i,gap in enumerate(np.diff(active)):
        if i+1>hz//8 and gap-1>=int(.30*hz) and last-active[i+1]+1<=int(.28*hz):
            last=int(active[i]); break
    out=y[max(0,first-int(.08*hz)):min(len(y),last+1+int(.14*hz))].copy()
    fade=min(int(.012*hz),len(out)//4)
    if fade>1:
        g=np.arange(fade,dtype=np.float32)/fade
        out[:fade]*=g; out[-fade:]*=g[::-1]
    return out

def write_wav(path,y):
    path.parent.mkdir(parents=True,exist_ok=True)
    with wave.open(str(path),"wb") as f:
        f.setparams((1,2,24000,0,"NONE","not compressed"))
        f.writeframes((np.clip(y,-1,1)*32767).astype("<i2").tobytes())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--models",type=Path,required=True)
    p.add_argument("--download",action="store_true")
    p.add_argument("--accept-research-license",action="store_true")
    p.add_argument("--check",action="store_true")
    p.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    p.add_argument("--reference",type=Path)
    p.add_argument("--prepare-reference",action="store_true")
    p.add_argument("--reference-start",type=float,default=0.)
    p.add_argument("--reference-duration",type=float,default=8.)
    p.add_argument("--inspect-reference",action="store_true",help="Validate local audio before requesting transcript")
    p.add_argument("--transcript",type=Path,help="Local UTF-8 file with exact reference transcript")
    p.add_argument("--text",type=Path,help="Local UTF-8 text file")
    p.add_argument("--output",type=Path)
    p.add_argument("--consent",action="store_true")
    p.add_argument("--steps",type=int,choices=[4,8,16,32],default=8)
    p.add_argument("--seconds",type=float)
    p.add_argument("--speed",type=float,default=1.)
    p.add_argument("--seed",type=int,default=42)
    a=p.parse_args()
    if a.download:
        if not a.accept_research_license: p.error("Requiere confirmar uso I+D y revisar licencias de pesos")
        download(a.models)
    if a.check or a.download:
        absent=missing(a.models)
        print(json.dumps({"missing":absent,"complete_by_size":not absent},indent=2))
        if absent: raise SystemExit(2)
        return
    if a.prepare_reference:
        if not a.reference or not a.output or not a.consent: p.error("Requiere archivo autorizado y salida nueva")
        try:
            print(json.dumps(prepare_reference(a.reference,a.output,a.reference_start,a.reference_duration),indent=2))
        except (ValueError, OSError) as exc:
            p.error(str(exc))
        return
    if a.inspect_reference:
        if not a.reference or not a.consent: p.error("Requiere archivo de referencia autorizado")
        try:
            print(json.dumps(inspect_reference(a.reference),indent=2))
        except (ValueError, OSError) as exc:
            p.error(str(exc))
        return
    if not a.accept_research_license or not a.consent or not all((a.reference,a.transcript,a.text,a.output)):
        p.error("Requiere licencia I+D, consentimiento y archivos locales de referencia, transcripcion, texto y salida")
    if a.output.exists() or a.output.suffix.lower()!=".wav": p.error("La salida debe ser un WAV nuevo")
    if not .5<=a.speed<=2 or (a.seconds is not None and not .8<=a.seconds<=8): p.error("Velocidad .5-2; duracion .8-8")
    try:
        x,hz=read_reference(a.reference)
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    ref=a.transcript.read_text(encoding="utf-8-sig").strip()
    text=a.text.read_text(encoding="utf-8-sig").strip()
    if not ref or not text or len(ref)>2000 or len(text)>350: p.error("Textos vacios o demasiado largos")
    t=time.perf_counter()
    e=Engine(a.models,a.device)
    y,stats=e.clone(x,hz,ref,text,a.steps,a.seconds,a.speed,a.seed)
    write_wav(a.output,y)
    print(json.dumps({**stats,"total_s":time.perf_counter()-t,"audio_s":len(y)/24000,"requested_device":a.device,"sample_rate":24000},indent=2))

if __name__=="__main__":
    main()
