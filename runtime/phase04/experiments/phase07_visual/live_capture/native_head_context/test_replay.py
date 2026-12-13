"""Guard per-photo evidence and prevent promotion by aggregate gains."""
import json
from pathlib import Path
import unittest

P = Path(__file__).resolve().parent


class FrozenContextTest(unittest.TestCase):
    def test_skin_gain_is_not_strand_success(self):
        report=json.loads((P/'replay.v26.json').read_text())
        self.assertTrue(report['baselineMatched'])
        for mode,case in report['acceptance'].items():
            self.assertEqual(case['passesByPhoto'],[False,False,False])
            self.assertFalse(case['jointDevelopmentGate'])
            rows=[r['modes'][mode] for r in report['rows']]
            self.assertEqual([r['anyAlpha']['skinProposed'] for r in rows],[0,0,0])
            self.assertEqual([s['supportedSamples'] for r in rows
                for s in r['fractionalAlpha']['segments']],[0,1,0,2])
            self.assertTrue(all(r['anyAlpha']['uncertainProposed']>0 for r in rows))
        for k in ('releaseAccepted','trained','rendered','routedInStudio','physicalIphone','independentReview'):
            self.assertFalse(report[k])
        for name in ('build.py','shell.js','vision.mjs'):
            self.assertNotIn('native_head_context',(P.parent/name).read_text())
