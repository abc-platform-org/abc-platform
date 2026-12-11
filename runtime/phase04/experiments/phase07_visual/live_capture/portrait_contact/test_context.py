"""Run source-isolation, unknown-label and no-vacuous-pass controls."""
import unittest
from pathlib import Path
import json
import sys

import numpy as np

from context import report, residual, score
from freeze import label_image, run, source_manifest


class Contact(unittest.TestCase):
    def test_same_rgb_is_ambiguous(self):
        background=np.array([[.19,.11,.09]])
        hair=.61*background
        obs=background+.45*(hair-background)
        mixed,_=residual(obs,background,hair-background,.11,.85)
        shadow,_=residual(obs,background,-background,0,.75)
        np.testing.assert_allclose(mixed,shadow,atol=1e-10)

    def test_uncertain_has_a_separate_meaning(self):
        q=label_image((12,12),[[2,'line','a visible strand',[[2,3],[8,3]]],
            [4,'line','ambiguous interruption',[[5,2],[5,4]]]])
        self.assertEqual(int(q[3,3]),2)
        self.assertEqual(int(q[3,5]),4)
        with self.assertRaisesRegex(ValueError,'CONFLICTING'):
            label_image((12,12),[[2,'line','a strand',[[2,3],[8,3]]],
                [5,'line','not scalp',[[5,2],[5,4]]]])

    def test_no_pass_without_held_contact(self):
        self.assertEqual(report([])['result'],'DEVELOPMENT_GATE_NOT_MET')
        r=dict(id='A',partition='challenge',status='FROZEN_FIELDS',markedContacts=100,
            alternative=dict(skin=0,protected=0,contact=90,unresolved=0))
        self.assertEqual(report([r])['result'],'DEVELOPMENT_GATE_NOT_MET')
        self.assertEqual(report([r,r.copy()])['result'],'DEVELOPMENT_GATE_NOT_MET')
        self.assertEqual(report([r,{**r,'id':'B'}])['result'],'DEVELOPMENT_GATE_PASS')
        bad={**r,'id':'B','alternative':{**r['alternative'],'protected':1}}
        self.assertEqual(report([r,bad])['result'],'DEVELOPMENT_GATE_NOT_MET')

    def test_verified_reproduction(self):
        root,fields=self.paths
        self.assertEqual(len(source_manifest()),6)
        m=root/'inputs.v23.json'
        first=json.loads(m.read_text())
        self.assertEqual(run(root,True),first)
        recorded=json.loads(Path(__file__).with_name('replay.v23.json').read_text())
        self.assertEqual(score(m,fields),recorded['freshDevelopment'])
        self.assertFalse(recorded['releaseAccepted'])


if __name__=='__main__':
    if len(sys.argv)!=3:
        raise SystemExit('Expected prepared root and local camera fields')
    Contact.paths=tuple(map(Path,sys.argv[1:]))
    unittest.main(argv=[sys.argv[0]])
