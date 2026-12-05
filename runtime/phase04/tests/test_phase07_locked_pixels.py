from unittest import TestCase
from PIL import Image

from experiments.phase07_visual import locked_pixels as lock


class LockedPixelTests(TestCase):
    def test_exact_copy_outside_mask_with_full_grid_candidate(self):
        source, candidate, editable, protected = lock._fixture("middle_grid")
        output = lock._composite(source, candidate, editable, protected)
        self.assertNotEqual(source.tobytes(), candidate.tobytes())
        for y in range(source.height):
            for x in range(source.width):
                point = (x, y)
                expected = candidate if editable.getpixel(point) else source
                self.assertEqual(output.getpixel(point), expected.getpixel(point), point)

    def test_clean_output_keeps_all_locked_pixels_and_remains_review_only(self):
        for palette in lock.PALETTES:
            with self.subTest(palette=palette):
                row = lock.run_case(palette)
                self.assertEqual(row["changed_outside_mask"], 0)
                self.assertEqual(row["changed_in_protected_patch"], 0)
                self.assertEqual(row["edited_within_mask"], 576)
                self.assertEqual(row["qa_status"], "REQUIRES_REVIEW")
                self.assertTrue(row["source_unchanged"])

    def test_single_channel_change_in_one_locked_pixel_is_rejected(self):
        for palette in lock.PALETTES:
            with self.subTest(palette=palette):
                row = lock.run_case(palette, "locked_adjacent")
                self.assertEqual(row["changed_outside_mask"], 1)
                self.assertEqual(row["changed_in_protected_patch"], 0)
                self.assertEqual(row["qa_status"], "FAILED")
                self.assertEqual(row["failures"], ["LOCKED_REGION_PIXELS_CHANGED"])

    def test_single_change_in_protected_patch_also_fails_face_guard(self):
        for palette in lock.PALETTES:
            with self.subTest(palette=palette):
                row = lock.run_case(palette, "protected_patch")
                self.assertEqual(row["changed_outside_mask"], 1)
                self.assertEqual(row["changed_in_protected_patch"], 1)
                self.assertEqual(row["qa_status"], "FAILED")
                self.assertIn("PROTECTED_FACE_PIXELS_CHANGED", row["failures"])

    def test_unchanged_output_is_not_reported_as_an_edit(self):
        row = lock.run_case("middle_grid", "no_edit")
        self.assertEqual(row["source_sha256"], row["output_sha256"])
        self.assertEqual(row["qa_status"], "FAILED")
        self.assertEqual(row["failures"], ["NO_EDIT_WITHIN_ALLOWED_REGION"])

    def test_mask_geometry_overlap_and_non_binary_are_rejected(self):
        source, candidate, editable, protected = lock._fixture("middle_grid")
        for mask, error in ((Image.new("L", (48, 47)), "FIXTURE_GEOMETRY_MISMATCH"),
                            (protected, "EDIT_OVERLAPS_PROTECTED"),
                            (Image.new("L", lock.SIZE), "EMPTY_OR_NON_BINARY_MASK")):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                lock._composite(source, candidate, mask, protected)
        editable.putpixel((0, 0), 128)
        with self.assertRaisesRegex(ValueError, "EMPTY_OR_NON_BINARY_MASK"):
            lock._composite(source, candidate, editable, protected)

    def test_report_is_reproducible_and_never_asserts_approval_or_identity(self):
        report = lock.report()
        self.assertEqual(report, lock.report())
        self.assertEqual(len(report["cases"]), 12)
        for case in report["cases"]:
            self.assertTrue(case["source_unchanged"])
            self.assertFalse(case["identity_verified"])
            self.assertFalse(case["release_approved"])
            self.assertFalse(case["execution_authorized"])
