import unittest
import numpy as np
from pack import sources, variants

class TestPairedSkin(unittest.TestCase):
    def test_known_layers_are_immutable_and_different_from_shadow(self):
        rgb = np.full((40, 40, 3), [184, 138, 117], np.uint8)
        r = variants(rgb, 20051)
        s = variants(rgb.copy(), 20051)
        for a, b in zip(r, s):
            self.assertTrue(np.array_equal(a, b))
        plus, minus, alpha, marks = r
        self.assertTrue(np.array_equal(plus[alpha == 0], rgb[alpha == 0]))
        self.assertGreater(np.sum(marks == 2), 20)
        self.assertGreater(np.sum(marks == 3), 0)
        self.assertTrue(np.any(minus != rgb))
        self.assertFalse(np.array_equal(plus, minus))

    def test_each_source_only_belongs_to_one_design_partition(self):
        d = sources()
        self.assertEqual(len({r["originalSha256"] for r in d}), 5)
        self.assertEqual(sorted(r["partition"] for r in d),
                         ["calibration", "challenge", "design", "design", "design"])

if __name__ == "__main__":
    unittest.main()
