"""No runtime weights needed: exercise proposal validation and abstention."""
import unittest
import numpy as np
from segmentation_policy import fuse_masks

class SegmentationPolicyTest(unittest.TestCase):
    def setUp(self):
        self.binary = np.zeros((2, 40, 40), dtype=np.float32)
        self.classes = np.zeros((6, 40, 40), dtype=np.float32)
        self.binary[1, 6:31, 9:27] = .9
        self.classes[1, 6:31, 9:27] = .9

    def test_face_lock_is_never_proposed(self):
        self.classes[3, 17:23, 14:19] = .8
        diag, proposal = fuse_masks(self.binary, self.classes)
        self.assertEqual(diag["agreement_iou"], 1)
        self.assertEqual(diag["proposal_pixels"], 420)
        self.assertEqual(int(proposal["matte"][proposal["locked"] != 0].sum()), 0)

    def test_disagreement_withholds(self):
        self.classes[1].fill(0)
        self.classes[1, 6:31, 19:35] = .9
        diag, proposal = fuse_masks(self.binary, self.classes)
        self.assertLess(diag["agreement_iou"], .82)
        self.assertIsNone(proposal)

    def test_no_person_withholds(self):
        self.binary.fill(0)
        self.classes.fill(0)
        diag, proposal = fuse_masks(self.binary, self.classes)
        self.assertEqual(diag["proposal_pixels"], 0)
        self.assertIsNone(proposal)

    def test_invalid_tensors_are_not_cast_or_clipped(self):
        with self.assertRaises(ValueError):
            fuse_masks(self.binary, self.classes[:, :-1])
        self.classes[1, 8, 10] = np.nan
        with self.assertRaises(ValueError):
            fuse_masks(self.binary, self.classes)

if __name__ == "__main__":
    unittest.main()
