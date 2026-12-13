"""Numerical regression for the layer solver, separate from portrait scores."""
import unittest
import numpy as np
from solve import solve

class TestFractional(unittest.TestCase):
    def test_exact_anchors_and_fractional_midpoint(self):
        # A constant foreground and background give a known linear alpha
        # ramp. Put only endpoint columns in the trimap, not the target alpha.
        h,w=20,26
        alpha=np.tile(np.linspace(1,0,w,dtype=np.float32),(h,1))
        f=np.array([.09,.037,.018],np.float32)
        b=np.array([.47,.31,.23],np.float32)
        a=alpha[...,None]*f+(1-alpha[...,None])*b
        fg=np.zeros((h,w),bool);fg[:,0]=True
        bg=np.zeros((h,w),bool);bg[:,-1]=True
        out=solve(a,fg,bg,np.full((h,w),.5,np.float32),epsilon=1e-8,prior_weight=.000001)
        self.assertTrue(np.all(out[fg]==1))
        self.assertTrue(np.all(out[bg]==0))
        self.assertLess(float(np.abs(out-alpha).mean()),.035)
        self.assertAlmostEqual(float(out[10,10]),float(alpha[10,10]),delta=.045)

    def test_rejects_singular_or_conflicting_trimaps(self):
        rgb=np.ones((12,12,3),np.float32)
        fg=np.zeros((12,12),bool);bg=np.zeros_like(fg)
        with self.assertRaisesRegex(ValueError,"MISSING_ANCHORS"):
            solve(rgb,fg,bg,np.zeros_like(fg,dtype=np.float32))
        fg[4,4]=True;bg[4,4]=True
        with self.assertRaisesRegex(ValueError,"CONFLICTING"):
            solve(rgb,fg,bg,np.zeros_like(fg,dtype=np.float32))

if __name__=="__main__":
    unittest.main()
