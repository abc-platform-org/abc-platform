import json
from pathlib import Path
import unittest
import numpy as np
from strand_learned import fit_score, rgb_features, score_proposals, zero_false_calibration

class HeldoutStrandTest(unittest.TestCase):
    def test_score_separates_observable_fixture_and_requires_both_classes(self):
        x=np.array([[-5,5],[-4,6],[5,-5],[6,-4]],dtype=np.float64)
        y=np.array([False,False,True,True])
        model=fit_score(x,y)
        np.testing.assert_array_equal(model.scores(x)>0,y)
        with self.assertRaises(ValueError):fit_score(x,np.ones(4,dtype=bool))

    def test_cutoff_rejects_equal_calibration_negative_without_using_holdout(self):
        s=np.array([1.,2.,4.,5.]);positive=np.array([False,False,False,True])
        threshold=zero_false_calibration([(s,positive)])
        self.assertGreater(threshold,4.)
        self.assertEqual(score_proposals(s,threshold,np.array([0,0,80,255],dtype=np.uint8)),
            dict(opaque=1,picked_opaque=1,picked_mixed=0,picked_skin=0))

    def test_features_admit_only_canonical_bytes(self):
        rgb=np.zeros((24,24,3),dtype=np.uint8)
        self.assertEqual(rgb_features(rgb).shape,(24,24,13))
        with self.assertRaises(ValueError):rgb_features(rgb.astype(np.float32))

    def test_frozen_receipt_has_disjoint_sources_and_explicit_ambiguous_twins(self):
        here=Path(__file__).resolve().parent
        report=json.loads((here/"strand-heldout.synthetic.v1.json").read_text())
        source=lambda rows:{r["source_sha256"] for r in rows}
        self.assertEqual(len(report["rows"]),16)
        self.assertFalse(source(report["rows"])&source(report["train"]+report["calibrate"]))
        for key in ("curl","portrait-fixture"):
            fine,twin=(next(r for r in report["rows"] if r["id"]==key+"/"+case)
                       for case in ("FINE","AMBIGUOUS_TWIN"))
            self.assertEqual(fine["frame_sha256"],twin["frame_sha256"])
            self.assertNotEqual(fine["truth_sha256"],twin["truth_sha256"])
            self.assertEqual(fine["picked_opaque"]+fine["picked_mixed"]+fine["picked_skin"],twin["picked_skin"])
        self.assertEqual(report["synthetic_gate"],"NO_GO")
        self.assertIs(report["customer_release_authorized"],False)
        self.assertIs(report["phase_07_accepted"],False)

if __name__=="__main__":
    unittest.main()
