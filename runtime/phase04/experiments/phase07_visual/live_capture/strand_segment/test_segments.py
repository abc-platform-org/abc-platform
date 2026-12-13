"""Negative controls for reporting short or interrupted hair separately."""
import unittest
import numpy as np
from segments import score, arc_samples


class SegmentControls(unittest.TestCase):
    def setUp(self):
        self.shape=(80,130)
        self.z=np.zeros(self.shape,bool)

    def assay(self,rows,mask,un=None,protected=None):
        return score(self.shape,rows,self.z if un is None else un,
                     self.z if protected is None else protected,mask)

    def test_long_strand_cannot_hide_short_miss(self):
        rows=[dict(id='long',vertices=[(2,10),(110,10)]),
              dict(id='short',vertices=[(50,25),(58,25)])]
        mask=self.z.copy();mask[10,2:111]=True
        r=self.assay(rows,mask)
        self.assertEqual(r['missedSegments'],1)
        self.assertEqual(r['segments'][1]['recall'],0)
        self.assertEqual(r['segments'][0]['longestRunFraction'],1)
        self.assertFalse(r['releaseAccepted'])

    def test_explicit_gap_splits_the_run(self):
        rows=[dict(id='bent',vertices=[(3,6),(15,6)],gaps=[(5,8)])]
        mask=self.z.copy();mask[6,3:16]=True
        r=self.assay(rows,mask)['segments'][0]
        self.assertEqual((r['recall'],r['longestRunFraction']),(1,.5))

    def test_crossings_are_not_double_credited(self):
        rows=[dict(id='row',vertices=[(5,20),(25,20)]),
              dict(id='col',vertices=[(15,5),(15,25)])]
        mask=self.z.copy();mask[20,15]=True
        r=self.assay(rows,mask)
        self.assertEqual(r['missedSegments'],2)
        self.assertGreater(r['ambiguousCrossingProposed'],0)

    def test_protected_and_uncertain_cannot_support(self):
        q=self.z.copy();q[18,12:17]=True
        protect=self.z.copy();protect[18,12:14]=True
        unknown=self.z.copy();unknown[18,14:17]=True
        r=self.assay([dict(id='row',vertices=[(12,19),(16,19)])],q,unknown,protect)
        self.assertEqual((r['protectedProposed'],r['uncertainProposed'],r['missedSegments']),(2,3,1))

    def test_trace_geometry_and_unknown(self):
        y,x=arc_samples(self.shape,[(4,4),(14,4),(14,14)])
        self.assertEqual(len(y),21)
        with self.assertRaisesRegex(ValueError,'PATH_OUTSIDE_FRAME'):
            arc_samples(self.shape,[(4,4),(129.9,4)])
        r=self.assay([dict(id='gap',vertices=[(2,3),(5,3)],gaps=[(0,4)])], self.z)
        self.assertIsNone(r['segments'][0]['recall'])
        self.assertEqual(r['unknownSegments'],1)


if __name__=='__main__':
    unittest.main()
