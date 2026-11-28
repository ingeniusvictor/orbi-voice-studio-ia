import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
import wave
import numpy as np
import omnivoice_quality as q

class QualityTests(unittest.TestCase):
    def test_comparison_reuses_reference_and_seed(self):
        e=Mock()
        e.encode.return_value=np.zeros((8,411),dtype=np.int64)
        e.generate_segment.return_value=(np.ones(2400,dtype=np.float32)*.2,{})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.object(q,"Engine",return_value=e) as init,patch.object(q,"read_reference",return_value=(np.zeros(16*24000),24000)):
                report=q.compare(root,root/"reference.wav","Una referencia suficientemente larga para una prueba de calidad.","Hola mundo.",root/"output",[8,16,32])
            self.assertEqual(init.call_count,1)
            self.assertEqual(e.encode.call_count,1)
            self.assertEqual([c.args[3] for c in e.generate_segment.call_args_list],[8,16,32])
            self.assertEqual([c.args[6] for c in e.generate_segment.call_args_list],[42,42,42])
            for r in report["results"]:
                with wave.open(str(root/"output"/r["filename"]),"rb") as f:
                    self.assertEqual(f.getframerate(),24000)
                    self.assertEqual(f.getnframes(),2400)
            self.assertTrue((root/"output"/"metrics.json").is_file())
    def test_profile_validation(self):
        for steps in ([],[8,8],[99]):
            with self.assertRaises(ValueError):
                q.compare(Path("."),Path("."),"referencia","objetivo",Path("."),steps)

class StudioTests(unittest.TestCase):
    def test_local_voice_profile_preserves_source(self):
        import omnivoice_studio as studio
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"voice.wav"
            with wave.open(str(source),"wb") as f:
                f.setparams((1,2,24000,0,"NONE","not compressed"))
                f.writeframes(np.zeros(72000,dtype="<i2").tobytes())
            with patch.object(studio,"PROFILES",root/"profiles"):
                p=studio.new_profile("Prueba",source,"Hola mundo.")
                d=studio.PROFILES/p["id"]
                self.assertEqual((d/p["reference"]).read_bytes(),source.read_bytes())
                self.assertTrue((d/"preview.wav").is_file())
                self.assertEqual(studio.voices()[0]["transcript"],"Hola mundo.")
                studio.edit_voice(p["id"],studio.Edit(transcript="Texto corregido."))
                self.assertEqual(studio.voices()[0]["transcript"],"Texto corregido.")
                studio.delete_voice(p["id"])
                self.assertEqual(studio.voices(),[])
if __name__=="__main__": unittest.main()
