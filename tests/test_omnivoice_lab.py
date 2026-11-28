import unittest
import tempfile
import shutil
import subprocess
import wave
from pathlib import Path
from reference_audio import read_reference, inspect_reference
import numpy as np
from omnivoice_lab import frames_for, schedule, resolve_slots, MASK, postprocess, resample

class PortTests(unittest.TestCase):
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
        for seconds in (1,13):
            with self.assertRaisesRegex(ValueError,"2-12"):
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
        source=self.make_wav(13)
        p=self.root/"long.flac"
        subprocess.run([shutil.which("ffmpeg"),"-hide_banner","-loglevel","error","-i",str(source),str(p)],check=True,capture_output=True)
        with self.assertRaisesRegex(ValueError,"2-12"):
            read_reference(p)
    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg no disponible")
    def test_invalid_audio(self):
        p=self.root/"bad.wav"
        p.write_bytes(b"not audio")
        with self.assertRaisesRegex(ValueError,"No se pudo leer"):
            read_reference(p)

if __name__=="__main__": unittest.main()
