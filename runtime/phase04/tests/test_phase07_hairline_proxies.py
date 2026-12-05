from unittest import TestCase

from PIL import Image

from experiments.phase07_visual import hairline_proxies as proxy, soft_edge as soft


class HairlineProxyTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = proxy.report()["cases"]

    def test_matrix_rewards_only_reduced_edge_jump_without_leakage(self):
        clean = [row for row in self.rows if not row["injected"]]
        self.assertEqual(len(clean), 18)
        self.assertEqual(len({(r["shape"], r["light"], r["width"]) for r in clean}), 18)
        for r in clean:
            self.assertGreater(r["boundary_pairs"], 0)
            self.assertGreater(r["hard_jump_sum"], r["soft_jump_sum"])
            self.assertGreater(r["soft_jump_sum"], 0)
            self.assertEqual((r["outside_changes"], r["protected_changes"]), (0, 0))
            self.assertEqual(r["qa_status"], "REQUIRES_REVIEW")

    def test_even_lower_pre_injection_jump_cannot_override_locked_region_failure(self):
        denied = [row for row in self.rows if row["injected"]]
        self.assertEqual(len(denied), 18)
        for r in denied:
            self.assertGreater(r["hard_jump_sum"], r["soft_jump_sum"])
            self.assertEqual((r["outside_changes"], r["protected_changes"]), (1, 1))
            self.assertEqual(r["qa_status"], "FAILED")
            self.assertIn("PROTECTED_FACE_PIXELS_CHANGED", r["failures"])

    def test_shape_hole_remains_original(self):
        orig, proposed, mask, protected = proxy.fixture("parted", "mid")
        candidate, alpha = soft._composite(orig, proposed, mask, protected, 3)
        self.assertEqual(mask.getpixel((15, 12)), 0)
        self.assertEqual(alpha.getpixel((15, 12)), 0)
        self.assertEqual(candidate.getpixel((15, 12)), orig.getpixel((15, 12)))
        self.assertNotEqual(proposed.getpixel((15, 12)), orig.getpixel((15, 12)))

    def test_boundary_metric_counts_each_crossing_once_and_subtracts_source_jump(self):
        original = Image.new("RGB", (2, 2))
        original.putdata([(10, 10, 10), (15, 15, 15), (10, 10, 10), (15, 15, 15)])
        result = Image.new("RGB", (2, 2))
        result.putdata([(10, 10, 10), (25, 25, 25), (10, 10, 10), (25, 25, 25)])
        mask = Image.new("L", (2, 2))
        mask.putdata([0, 255, 0, 255])
        self.assertEqual(proxy.boundary_jump(original, result, mask), (2, 60))

    def test_reports_never_claim_identity_or_release(self):
        self.assertEqual(self.rows, proxy.report()["cases"])
        for r in self.rows:
            self.assertFalse(r["identity_verified"])
            self.assertFalse(r["release_approved"])
