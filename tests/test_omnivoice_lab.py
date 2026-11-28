import unittest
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
if __name__=="__main__": unittest.main()
