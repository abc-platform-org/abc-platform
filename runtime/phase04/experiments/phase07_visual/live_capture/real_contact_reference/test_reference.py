import unittest
import numpy as np
from freeze import rasterize
from score import diagnostic

class TestContactReference(unittest.TestCase):
    def test_unmarked_and_uncertain_are_not_bare_or_hair(self):
        mask=rasterize((20,12),{"bare":[[[1,1],[3,1]]],"mixed":[[[1,2],[3,2]]],
             "opaque":[[[1,3],[3,3]]],"uncertain":[[[1,1],[4,1],[4,4],[1,4]]]})
        self.assertEqual(list(mask[1,1:5]),[1,1,1,4])
        self.assertEqual(mask[0,0],0)
        self.assertEqual(mask[2,1],2)
        self.assertEqual(mask[3,1],3)
        with self.assertRaisesRegex(ValueError,"determinate"):
            rasterize((20,12),{"bare":[[[1,1],[3,1]]],"mixed":[[[3,1],[3,3]]]})

    def test_opaque_prediction_on_mixed_border_is_not_fractional_success(self):
        labels=np.array([[1,2,2,2,4,0]],np.uint8)
        alpha=np.array([[30,255,40,0,100,0]],np.uint8)
        q=diagnostic(labels,{"alpha":alpha,"lock":np.array([[0,0,0,1,0,0]],bool)})
        self.assertEqual(q["usableFractionalMixed"],1)
        self.assertEqual(q["opaqueMixed"],1)
        self.assertEqual(q["lockedMixed"],1)
        self.assertEqual(q["bareProposed"],1)
        with self.assertRaisesRegex(ValueError,"lock violated"):
            diagnostic(labels,{"alpha":alpha,"lock":np.ones_like(alpha,dtype=bool)})

if __name__=="__main__":
    unittest.main()
