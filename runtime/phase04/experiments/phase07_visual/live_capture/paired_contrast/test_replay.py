"""Checks where a numerical result could be mistaken for a shortcut."""
import json
import sys
import unittest
from pathlib import Path
import numpy as np
import replay


class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(replay.load_design(*cls.paths))
        cls.model = replay.fit(cls.rows)
        cls.cut = replay.freeze_cut([b for p,_,b,_ in cls.rows if p=='calibration'],cls.model)

    def test_strip_never_read(self):
        rng = np.random.default_rng(1791)
        rgb = rng.integers(0,256,(40,40,3),dtype=np.uint8)
        a = rng.random((40,40))
        altered = rgb.copy()
        altered[:2] = 255-altered[:2]
        altered_a = a.copy()
        altered_a[:2] = 0
        left = replay.triplet(rgb,rgb,a)
        right = replay.triplet(altered,altered,altered_a)
        for orig, modified in zip(left,right):
            np.testing.assert_array_equal(orig,modified)

    def test_partition_disjoint_and_paired(self):
        part = {p:[s for q,s,_,_ in self.rows if p==q]
                for p in ('design','calibration','challenge')}
        self.assertEqual(list(map(len,part.values())),[36,12,12])
        self.assertEqual(len(set().union(*map(set,part.values()))),5)
        self.assertEqual(sum(map(lambda x:len(set(x)),part.values())),5)

    def test_ambiguity_and_frozen_limits(self):
        self.assertEqual(replay.ambiguity(self.model,self.cut)['acceptedPixels'],0)
        recorded = json.loads((Path(__file__).parent/'replay.v21.json').read_text())
        self.assertEqual(replay.frozen_record(self.model,self.cut),recorded['freeze'])
        self.assertGreater(recorded['paired']['heldSourceIndependentGenerator']['bareProposed'],0)
        self.assertEqual(recorded['verdict'],'REJECT_DESIGN_GATE')


if __name__ == '__main__':
    # unittest parses argv before setUpClass, so supply only the suite name.
    args=sys.argv[1:]
    if len(args)!=2: raise SystemExit('Expected local pairs and prepared design folders')
    Controls.paths=tuple(map(Path,args))
    unittest.main(argv=[sys.argv[0]])
