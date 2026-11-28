import unittest
import tempfile
import shutil
import subprocess
import wave
from pathlib import Path
from reference_audio import read_reference, inspect_reference, prepare_reference
import numpy as np
from omnivoice_lab import frames_for, schedule, resolve_slots, MASK, postprocess, resample, normalize_higgs_codes, split_target, Engine

class PortTests(unittest.TestCase):
    def test_actual_higgs_layout(self):
        expected=(np.arange(8*411,dtype=np.int64)%1024).reshape(8,411)
        np.testing.assert_array_equal(normalize_higgs_codes(expected[:,None,:]),expected)
        np.testing.assert_array_equal(normalize_higgs_codes(expected[None,:,:]),expected)
        for invalid in (np.zeros((8,2,411),dtype=np.int64),np.full((8,1,411),1024),np.zeros((8,1,0),dtype=np.int64)):
            with self.assertRaises(RuntimeError): normalize_higgs_codes(invalid)
    def test_target_segmentation(self):
        text=" ".join(["Una frase de prueba para generar voz."]*8)
        chunks=split_target(text,"Referencia vocal de prueba",411,1)
        self.assertGreater(len(chunks),1)
        self.assertEqual(" ".join(chunks),text)
        self.assertTrue(all(frames_for(x,"Referencia vocal de prueba",411,1)[1]<=200 for x in chunks))
    def test_clone_reuses_reference(self):
        from unittest.mock import Mock
        e=Engine.__new__(Engine)
        e.encode=Mock(return_value=np.zeros((8,411),dtype=np.int64))
        e.generate_segment=Mock(return_value=(np.ones(2400,dtype=np.float32)*.2,{"frames":20,"generation_s":1,"decode_s":.1}))
        text=" ".join(["Una frase de prueba para generar voz."]*4)
        y,stats=e.clone(np.zeros(100),24000,"Referencia vocal de prueba",text,8,None,1,42)
        self.assertEqual(e.encode.call_count,1)
        self.assertGreater(stats["segments"],1)
        self.assertEqual(e.generate_segment.call_count,stats["segments"])
        self.assertEqual(len(y),2400*stats["segments"]+2880*(stats["segments"]-1))
    def test_schedule(self):
        for n in (160,400,1600):
            for s in (4,8,16,32):
                a=schedule(n,s)
                self.assertEqual(sum(a),n)
                self.assertTrue(all(x>=0 for x in a))
    def test_mask_reveal(self):
        tokens=np.full((8,20),MASK,dtype=np.int64)
        c=np.zeros((8,20,1025),dtype=np.float32)
        u=c.copy()
        c[...,7]=4
        c[...,MASK]=9
        rng=np.random.default_rng(42)
        for k in schedule(160,8): resolve_slots(tokens,c,u,k,rng)
        self.assertTrue(np.all(tokens==7))
    def test_duration(self):
        a,raw=frames_for("Hola mundo","Hola mundo",100,1)
        self.assertEqual((a,raw),(100,100))
        self.assertEqual(frames_for("Hola mundo","Hola mundo",100,2),(50,50))
        self.assertEqual(frames_for("a"*200,"a",100,1)[0],200)
    def test_resample(self):
        self.assertEqual(len(resample(np.ones(24000,dtype=np.float32),24000,16000)),16000)
    def test_silence(self):
        x=np.zeros(100,dtype=np.float32)
        np.testing.assert_array_equal(postprocess(x),x)
    def test_postprocess(self):
        x=np.concatenate([np.zeros(24000),np.ones(12000)*.2,np.zeros(24000)])
        y=postprocess(x)
        self.assertEqual(len(y),12000+1920+3360)
        self.assertAlmostEqual(y[0],0)
        self.assertAlmostEqual(y[-1],0)
class AudioImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
    def make_wav(self,seconds=3):
        p=self.root/"source.wav"
        x=(np.sin(2*np.pi*440*np.arange(24000*seconds)/24000)*8000).astype("<i2")
        with wave.open(str(p),"wb") as f:
            f.setparams((1,2,24000,0,"NONE","not compressed"))
            f.writeframes(x.tobytes())
        return p
    def test_pcm_and_original_unchanged(self):
        p=self.make_wav()
        before=p.read_bytes()
        self.assertEqual(inspect_reference(p)["duration_seconds"],3)
        self.assertEqual(p.read_bytes(),before)
    def test_renamed_pcm(self):
        p=self.make_wav().rename(self.root/"audio.mp3")
        self.assertEqual(inspect_reference(p)["duration_seconds"],3)
    def test_short_and_long_rejected(self):
        for seconds in (1,61):
            with self.assertRaises(ValueError):
                read_reference(self.make_wav(seconds))
    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg no disponible")
    def test_compressed_audio(self):
        source=self.make_wav()
        for ext,codec in [("flac","flac"),("mp3","libmp3lame"),("m4a","aac"),("ogg","libvorbis"),("webm","libopus")]:
            with self.subTest(ext=ext):
                target=self.root/("audio."+ext)
                subprocess.run([shutil.which("ffmpeg"),"-hide_banner","-loglevel","error","-nostdin","-i",str(source),"-c:a",codec,str(target)],check=True,capture_output=True)
                before=target.read_bytes()
                self.assertAlmostEqual(inspect_reference(target)["duration_seconds"],3,delta=.1)
                self.assertEqual(target.read_bytes(),before)
    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg no disponible")
    def test_compressed_long_rejected(self):
        source=self.make_wav(61)
        p=self.root/"long.flac"
        subprocess.run([shutil.which("ffmpeg"),"-hide_banner","-loglevel","error","-i",str(source),str(p)],check=True,capture_output=True)
        with self.assertRaisesRegex(ValueError,"2-60"):
            read_reference(p)
    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg no disponible")
    def test_invalid_audio(self):
        p=self.root/"bad.wav"
        p.write_bytes(b"not audio")
        with self.assertRaisesRegex(ValueError,"No se pudo leer"):
            read_reference(p)

    def test_long_import(self):
        for seconds in (34,36,40,60):
            source=self.make_wav(seconds)
            info=inspect_reference(source)
            self.assertEqual(info["duration_seconds"],seconds)
            self.assertFalse(info["needs_selection"])
            self.assertTrue(info["experimental_long_reference"])
            samples,hz=read_reference(source)
            self.assertEqual(len(samples)/hz,seconds)
            before=source.read_bytes()
            out=self.root/f"selected-{seconds}.wav"
            info=prepare_reference(source,out,5.5,8)
            self.assertEqual(info["start_seconds"],5.5)
            self.assertEqual(inspect_reference(out)["duration_seconds"],8)
            self.assertEqual(source.read_bytes(),before)
    def test_over_limit_and_bad_selection(self):
        with self.assertRaisesRegex(ValueError,"2-60"):
            inspect_reference(self.make_wav(61))
        source=self.make_wav(34)
        for start,duration in ((-1,8),(30,8),(0,13),(0,1),(float("nan"),8)):
            with self.assertRaises(ValueError):
                prepare_reference(source,self.root/"bad-selection.wav",start,duration)
        self.assertFalse((self.root/"bad-selection.wav").exists())
        with self.assertRaises(ValueError):
            prepare_reference(source,source,0,8)
    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg no disponible")
    def test_long_ogg_selection(self):
        source=self.make_wav(36)
        ogg=self.root/"long.ogg"
        subprocess.run([shutil.which("ffmpeg"),"-hide_banner","-loglevel","error","-i",str(source),"-c:a","libvorbis",str(ogg)],check=True,capture_output=True)
        info=inspect_reference(ogg)
        self.assertAlmostEqual(info["duration_seconds"],36,delta=.1)
        self.assertFalse(info["needs_selection"])
        self.assertTrue(info["experimental_long_reference"])
        self.assertAlmostEqual(len(read_reference(ogg)[0])/24000,36,delta=.1)
        out=self.root/"selected.wav"
        prepare_reference(ogg,out,10,8)
        self.assertEqual(inspect_reference(out)["duration_seconds"],8)

    def test_asr_full_reference(self):
        from types import SimpleNamespace
        from reference_asr import transcribe_reference
        source=self.make_wav(36)
        class FakeModel:
            def transcribe(self,audio,**kwargs):
                assert len(audio)==36*16000
                assert kwargs["language"]=="es"
                return iter([SimpleNamespace(text=" Hola"),SimpleNamespace(text=" mundo ")]),None
        self.assertEqual(transcribe_reference(source,FakeModel()),"Hola mundo")

if __name__=="__main__": unittest.main()
