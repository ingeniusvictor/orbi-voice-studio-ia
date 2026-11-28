"""Quality comparison using one model load and one reference encoding."""
import argparse
import json
from pathlib import Path
import time
import numpy as np
from omnivoice_lab import Engine, split_target, postprocess, write_wav
from reference_audio import read_reference

def compare(models, reference, transcript, target, output, steps, device="cpu", seed=42):
    if not transcript.strip() or not target.strip() or len(transcript)>2000 or len(target)>350:
        raise ValueError("Transcripcion o texto fuera de rango (maximo objetivo 350 caracteres).")
    if not steps or len(set(steps))!=len(steps) or any(s not in (4,8,16,32) for s in steps):
        raise ValueError("Perfiles invalidos.")
    output.mkdir(parents=True,exist_ok=False)
    t=time.perf_counter()
    x,hz=read_reference(reference)
    engine=Engine(models,device)
    load_s=time.perf_counter()-t
    t=time.perf_counter()
    prefix=engine.encode(x,hz)
    encode_s=time.perf_counter()-t
    chunks=split_target(target,transcript,prefix.shape[1],1.)
    report={"device":device,"seed":seed,"reference_seconds":len(x)/hz,
            "reference_frames":prefix.shape[1],"load_s":load_s,"encode_s":encode_s,
            "segments":len(chunks),"results":[]}
    for step in steps:
        start=time.perf_counter()
        parts=[]
        for i,chunk in enumerate(chunks):
            print(f"Perfil {step} pasos, segmento {i+1}/{len(chunks)}",flush=True)
            y,_=engine.generate_segment(prefix,transcript,chunk,step,None,1.,seed+i)
            parts.append(postprocess(y))
        gap=np.zeros(2880,dtype=np.float32)
        y=np.concatenate([p for i,v in enumerate(parts) for p in ([gap,v] if i else [v])])
        if not y.size or not np.isfinite(y).all(): raise RuntimeError("Audio no valido")
        filename=f"pasos-{step}.wav"
        write_wav(output/filename,y)
        elapsed=time.perf_counter()-start
        report["results"].append({"steps":step,"filename":filename,"seconds":len(y)/24000,
                                  "compute_s":elapsed,"rtf":elapsed/(len(y)/24000)})
        (output/"metrics.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--models",type=Path,required=True)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--transcript",type=Path,required=True)
    p.add_argument("--text",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--steps",type=int,nargs="+",default=[8,16,32])
    p.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    p.add_argument("--consent",action="store_true")
    p.add_argument("--accept-research-license",action="store_true")
    a=p.parse_args()
    if not a.consent or not a.accept_research_license: p.error("Requiere autorizacion y licencia I+D")
    print(json.dumps(compare(a.models,a.reference,a.transcript.read_text(encoding="utf-8-sig"),
                      a.text.read_text(encoding="utf-8-sig"),a.output,a.steps,a.device),indent=2))

if __name__=="__main__": main()
