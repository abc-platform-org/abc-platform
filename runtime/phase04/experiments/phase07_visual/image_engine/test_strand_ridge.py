import copy
import json
from pathlib import Path
import unittest
import numpy as np
from strand_ridge import locate_strand_hints
from strand_single_frame_challenge import CASES, NEGATIVES, adjudicate, make_scene

def fixture():
    plane=np.zeros((48,48),dtype=np.uint8)
    rgb=np.full((48,48,3),175,dtype=np.uint8)
    rgb[5:42,17:19]=50
    corridor=plane.copy()
    corridor[4:46,4:44]=1
    anchors=plane.copy()
    anchors[5,17]=1
    return rgb,corridor,anchors,plane

class StrandRidgeTest(unittest.TestCase):
    def test_detect_narrow_continuous_path_without_altering_input(self):
        rgb,corridor,anchors,excluded=fixture()
        old=rgb.copy()
        mask=locate_strand_hints(rgb,corridor,anchors,excluded)
        self.assertGreater(np.count_nonzero(mask[8:37,17:19]),35)
        self.assertFalse(np.any(mask[~corridor.astype(bool)]))
        np.testing.assert_equal(rgb,old)

    def test_missing_anchor_or_blocked_corridor_cannot_be_bridged(self):
        rgb,corridor,anchors,excluded=fixture()
        self.assertFalse(np.any(locate_strand_hints(rgb,corridor,np.zeros_like(anchors),excluded)))
        excluded[20,:]=1
        out=locate_strand_hints(rgb,corridor,anchors,excluded)
        self.assertTrue(np.any(out[:20]))
        self.assertFalse(np.any(out[20:]))
        excluded[5,17]=1
        self.assertFalse(np.any(locate_strand_hints(rgb,corridor,anchors,excluded)))

    def test_reject_malformed_guides_and_suppress_isolated_mark(self):
        rgb,corridor,anchors,excluded=fixture()
        rgb[18:30,31:33]=50
        self.assertFalse(np.any(locate_strand_hints(rgb,corridor,anchors,excluded)[18:30,31:33]))
        with self.assertRaises(ValueError):
            locate_strand_hints(rgb,corridor+1,anchors,excluded)

    def test_semantic_negative_labels_are_never_input_hints(self):
        rgb=np.full((480,320,3),175,dtype=np.uint8)
        result,truth=make_scene(rgb,"CONNECTED_MARK_NEGATIVE")
        self.assertFalse(np.any(truth))
        self.assertTrue(np.any(result!=rgb))

    def test_gate_rejects_each_failure_mode(self):
        rows=[dict(case=c,opaque=0 if c in NEGATIVES else 100,
                   hints_opaque=0 if c in NEGATIVES else 85,hints_mixed=0,hints_protected=0) for c in CASES]
        self.assertEqual(adjudicate(rows),"PASS_SYNTHETIC_HINTS_ONLY")
        for patch in (dict(hints_opaque=84),dict(hints_mixed=1),dict(hints_protected=1)):
            variant=copy.deepcopy(rows);variant[1].update(patch)
            self.assertEqual(adjudicate(variant),"NO_GO")
        self.assertEqual(adjudicate(rows[:-1]),"NO_GO")

    def test_frozen_receipt_compares_identical_baseline_frames(self):
        here=Path(__file__).resolve().parent
        baseline=json.loads((here/"strand-layers.synthetic.v1.json").read_text())["single_frame"]["rows"]
        latest=json.loads((here/"strand-ridge.synthetic.v1.json").read_text())
        for original,candidate in zip(baseline,latest["rows"]):
            self.assertEqual(original["frame_sha256"],candidate["frame_sha256"])
            self.assertEqual(original["opaque"],candidate["opaque"])
        self.assertEqual(adjudicate(latest["rows"]),"NO_GO")
        self.assertIs(latest["render_executed"],False)

if __name__=="__main__":
    unittest.main()
