"""Offline reference transcription for ORBI Voice; separate ASR environment."""
import argparse
from pathlib import Path
import sys
import numpy as np
from reference_audio import read_reference

MODEL_REPO = "Systran/faster-whisper-base"

def transcribe_reference(path, model):
    audio,hz=read_reference(path)
    if hz != 16000:
        n=round(len(audio)*16000/hz)
        audio=np.interp(np.arange(n,dtype=np.float64)*hz/16000,
                        np.arange(len(audio)),audio).astype(np.float32)
    segments,info=model.transcribe(audio,language="es",beam_size=5,
                                  vad_filter=False,condition_on_previous_text=False)
    transcript=" ".join(seg.text.strip() for seg in segments if seg.text.strip())
    if not transcript:
        raise ValueError("Whisper no detecto texto; use una grabacion con voz clara.")
    return transcript

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--download",action="store_true")
    p.add_argument("--reference",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.download:
        from huggingface_hub import snapshot_download
        snapshot_download(repo_id=MODEL_REPO,local_dir=str(a.model),
                          allow_patterns=["config.json","model.bin","tokenizer.json","vocabulary.*","preprocessor_config.json"])
    if not a.reference:
        if not a.download: p.error("Falta referencia")
        return
    if not a.output or a.output.exists() or a.output.resolve()==a.reference.resolve():
        p.error("Salida de transcripcion nueva requerida")
    from faster_whisper import WhisperModel
    model=WhisperModel(str(a.model),device="cpu",compute_type="int8",cpu_threads=4,local_files_only=True)
    text=transcribe_reference(a.reference,model)
    with a.output.open("x",encoding="utf-8") as f:
        f.write(text)
    print("Transcripcion local finalizada.",flush=True)

if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,RuntimeError) as exc:
        print("ASR: "+str(exc),file=sys.stderr)
        sys.exit(1)
