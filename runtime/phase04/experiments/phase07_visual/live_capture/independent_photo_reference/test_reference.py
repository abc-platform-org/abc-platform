"""Protect the separation of photo rights, measurement, and product gates."""
import json
from pathlib import Path
import unittest

from replay import cohort


class ReferenceTest(unittest.TestCase):
    def test_evaluation_only_with_separate_originals_and_capture(self):
        rows,_=cohort()
        self.assertEqual(len(rows),4)
        self.assertEqual(len({r['capture'] for r in rows}),4)
        self.assertTrue(all(r['intendedUse']=='LOCAL_INTERNAL_EVALUATION_ONLY' for r in rows))
        self.assertEqual(sum(r['role']=='visible-contact-positive' for r in rows),2)

    def test_reports_both_positive_denominators_without_release_claim(self):
        p=Path(__file__).parent
        report=json.loads((p/'audit.v28.json').read_text())
        self.assertEqual(report['eligiblePositives'],2)
        self.assertEqual([r['fractional']['segments'][0]['scoreableSamples'] for r in report['rows']
                          if r['role']=='visible-contact-positive'],[36,28])
        for k in ('trainingAllowed','rendered','releaseAccepted','physicallyMeasuredAlpha','independentReviewer'):
            self.assertIs(report[k],False)
        for r in report['rows']:
            self.assertEqual(set(r['frozenV26']),{'headOnly','headAndDetail'})
        for name in ('build.py','shell.js','vision.mjs'):
            self.assertNotIn('independent_photo_reference',(p.parent/name).read_text())
