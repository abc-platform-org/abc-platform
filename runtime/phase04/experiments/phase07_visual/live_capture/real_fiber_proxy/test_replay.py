"""Test trajectory propagation, conservative threshold and fixture integrity."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

from replay import P, calibrated, cohort, continuations, verified


class Continuity(unittest.TestCase):
    def test_isolated_ridge_is_not_a_path(self):
        a=np.zeros((8,41,41),np.float32)
        a[0,20,20]=a[4,20,20]=.5
        self.assertEqual(float(continuations(a).max()),0)

    def test_two_way_alignment(self):
        a=np.zeros((8,41,41),np.float32)
        a[[0,4],20,4:37]=.6
        self.assertAlmostEqual(float(continuations(a)[20,20]),.6)
        self.assertEqual(float(continuations(a)[20,4]),0)
        # Vertical evidence does not support a horizontal ridge.
        a=np.roll(a,2,axis=0)
        self.assertEqual(float(continuations(a).max()),0)

    def test_held_set_does_not_move_cut(self):
        m=np.array([[True]])
        rows=[{'partition':'calibration','bare':m,'path':np.array([[.5]],np.float32)},
              {'partition':'challenge','bare':m,'path':np.array([[999]],np.float32)}]
        self.assertLess(calibrated(rows,'path'),.51)
        self.assertGreater(calibrated(rows,'path'),.5)

    def test_raster_digest_failure(self):
        q=cohort(P/'sources.v22.json')[0]
        with TemporaryDirectory() as tmp:
            dst=Path(tmp)/(q['id']+'-image.png')
            dst.write_bytes(b'Edited data')
            with self.assertRaisesRegex(ValueError,'HASH'):
                verified(Path(tmp),q,'image')


if __name__=='__main__':
    unittest.main()
