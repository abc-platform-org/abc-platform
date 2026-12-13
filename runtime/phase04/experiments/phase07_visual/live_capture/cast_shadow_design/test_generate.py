"""Govern geometry split, optical labels and non-admission to Studio."""
import json
from pathlib import Path
import unittest

import numpy as np

from generate import FAMILIES, exact_overlap_control, render


class CastShadowDesignTest(unittest.TestCase):
    def test_partitions_separate_both_seeds_and_geometry_family(self):
        seeds=set()
        layout=set()
        for family,ids in FAMILIES.values():
            self.assertFalse(seeds.intersection(ids))
            self.assertFalse(layout.intersection(family))
            seeds.update(ids)
            layout.update(family)
        self.assertEqual(len(seeds),60)

    def test_only_visible_geometry_changes_positive_arm(self):
        r=render(27208,'tight-wave')
        a=r['alpha']
        self.assertTrue(np.all((a>=0)&(a<=1)))
        self.assertTrue(r['mixed'].any() and r['shadow_only'].any())
        np.testing.assert_array_equal(r['hair'][a==0],r['shadow'][a==0])
        self.assertFalse(np.any(r['shadow_only']&(a>0)))
        self.assertFalse(np.any(r['uncertain']&~r['mixed']))
        self.assertFalse(np.any(a[:3]))

    def test_byte_identical_hair_and_shadow_requires_unknown(self):
        control=exact_overlap_control()
        self.assertTrue(control['sameObservedBytes'])
        self.assertEqual(control['distinctHairCoverage'],[.4,0.])
        self.assertEqual(control['requiredDisposition'],'UNCERTAIN')

    def test_report_disallows_single_darkness_or_fixed_border_shortcuts(self):
        p=Path(__file__).resolve().parent
        r=json.loads((p/'audit.v27.json').read_text())
        self.assertEqual(len({q['sha256'] for q in r['content']}),60)
        self.assertEqual(len({q['id'] for q in r['content']}),60)
        for totals in r['totals'].values():
            self.assertTrue(totals['matchedOutsideFiber'])
            self.assertGreater(totals['darkHair'],0)
            self.assertGreater(totals['brightHair'],0)
            self.assertNotIn(0,totals['rowsWithHair'])
        for k in ('realPhotoUsed','trained','routedInStudio','releaseAccepted'):
            self.assertIs(r[k],False)
        for name in ('build.py','shell.js','vision.mjs'):
            self.assertNotIn('cast_shadow_design',(p.parent/name).read_text())
