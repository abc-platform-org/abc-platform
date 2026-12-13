"""Guard the bounds and verify that diagnostic evidence cannot certify release."""
import json
import unittest

import numpy as np

from score_ablation import P, greatest_safe_threshold


class TestAblation(unittest.TestCase):
    def test_threshold_is_inclusive_and_handles_saturation(self):
        x = np.array([0, 170, 171, 255],dtype=np.uint8)
        for mask, expected in (([0,1,0,0],171),([0,0,0,1],256),([0,0,0,0],1)):
            forbidden = np.array(mask,dtype=bool)
            floor = greatest_safe_threshold(x,forbidden)
            self.assertEqual(floor,expected)
            self.assertFalse(((x>=floor)&forbidden).any())
            if forbidden.any():
                self.assertTrue(((x>=floor-1)&forbidden).any())

    def test_candidate_does_not_improve_fractional_strands(self):
        report = json.loads((P / "replay.v25.json").read_text())
        self.assertTrue(report['baselineMatched'])
        self.assertEqual([r['id'] for r in report['rows']],['E41','E42','E48'])
        first = report['rows'][0]['realMatte']
        self.assertEqual((first['hair']['anyAlpha']['skin'],first['multiclass']['anyAlpha']['skin']),(53,95))
        coverage = {k:sum(p['hits'] for r in report['rows']
                          for p in r['realMatte'][k]['fractional']['strands'])
                    for k in ('hair','binary','multiclass')}
        self.assertEqual(coverage,dict(hair=3,binary=1,multiclass=3))
        for k in ('releaseAccepted','training','independentReview','physicalIphone','rendered','routedInStudio'):
            self.assertIs(report[k],False)
        for name in ('build.py','shell.js','vision.mjs'):
            self.assertNotIn('recognizer_ablation',(P.parent/name).read_text())
