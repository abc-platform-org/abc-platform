from unittest import TestCase

from PIL import Image, ImageDraw

from experiments.phase07_visual import locked_pixels as hard, soft_edge as soft


class SoftEdgeTests(TestCase):
    def test_clean_matrix_matches_exact_geometry_and_never_changes_locked_bytes(self):
        for palette in hard.PALETTES:
            for width in soft.WIDTHS:
                with self.subTest(palette=palette, width=width):
                    row = soft.run_case(palette, width)
                    self.assertEqual(row["qa_status"], "REQUIRES_REVIEW")
                    self.assertEqual(row["changed_outside_mask"], 0)
                    self.assertEqual(row["changed_in_protected_patch"], 0)
                    self.assertEqual(row["core_pixels"], (32 - 2 * width) * (18 - 2 * width))
                    self.assertEqual(row["edge_pixels"] + row["core_pixels"], 576)
                    self.assertEqual(row["levels"],
                                     [0] + [255 * i // (width + 1) for i in range(1, width + 1)] + [255])

    def test_every_pixel_matches_independent_rectangle_and_blend_oracle(self):
        source, candidate, editable, protected = hard._fixture("middle_grid")
        out, alpha = soft._composite(source, candidate, editable, protected, 3)
        x0, y0, x1, y1 = hard.EDIT
        for y in range(source.height):
            for x in range(source.width):
                point = x, y
                d = min(x - x0, x1 - x, y - y0, y1 - y)
                opacity = 0 if d < 0 else min(255, 255 * (d + 1) // 4)
                self.assertEqual(alpha.getpixel(point), opacity, point)
                expected = tuple((a * (255 - opacity) + b * opacity + 127) // 255
                                 for a, b in zip(source.getpixel(point), candidate.getpixel(point)))
                self.assertEqual(out.getpixel(point), expected, point)

    def test_frame_boundary_and_mask_hole_are_not_extended(self):
        editable = Image.new("L", hard.SIZE)
        draw = ImageDraw.Draw(editable)
        draw.rectangle((0, 0, 30, 25), fill=255)
        draw.rectangle((10, 10, 13, 13), fill=0)
        alpha = soft._alpha(editable, 3)
        self.assertEqual(alpha.getpixel((0, 15)), 63)
        self.assertEqual(alpha.getpixel((9, 10)), 63)
        self.assertEqual(alpha.getpixel((10, 10)), 0)
        self.assertEqual(alpha.getpixel((31, 20)), 0)
        self.assertEqual(alpha.getpixel((21, 20)), 255)

    def test_single_locked_pixel_is_denied_even_with_feathering(self):
        for palette in hard.PALETTES:
            for width in soft.WIDTHS:
                with self.subTest(palette=palette, width=width):
                    row = soft.run_case(palette, width, "locked_adjacent")
                    self.assertEqual(row["changed_outside_mask"], 1)
                    self.assertEqual(row["failures"], ["LOCKED_REGION_PIXELS_CHANGED"])

    def test_single_protected_pixel_is_denied_even_with_feathering(self):
        for palette in hard.PALETTES:
            for width in soft.WIDTHS:
                with self.subTest(palette=palette, width=width):
                    row = soft.run_case(palette, width, "protected_patch")
                    self.assertEqual(row["changed_outside_mask"], 1)
                    self.assertEqual(row["changed_in_protected_patch"], 1)
                    self.assertEqual(row["qa_status"], "FAILED")
                    self.assertIn("PROTECTED_FACE_PIXELS_CHANGED", row["failures"])

    def test_unsupported_width_or_too_thin_mask_is_rejected(self):
        source, candidate, editable, protected = hard._fixture("middle_grid")
        for width in (0, True, 1.5, 9):
            with self.subTest(width=width), self.assertRaisesRegex(ValueError, "UNSUPPORTED_SOFT_EDGE_WIDTH"):
                soft._composite(source, candidate, editable, protected, width)
        narrow = Image.new("L", hard.SIZE)
        ImageDraw.Draw(narrow).line((8, 4, 39, 4), fill=255)
        with self.assertRaisesRegex(ValueError, "SOFT_EDGE_CORE_EMPTY"):
            soft._composite(source, candidate, narrow, protected, 1)

    def test_existing_hard_lock_validation_also_protects_soft_mode(self):
        source, candidate, editable, protected = hard._fixture("middle_grid")
        with self.assertRaisesRegex(ValueError, "EDIT_OVERLAPS_PROTECTED"):
            soft._composite(source, candidate, protected, protected, 3)
        editable.putpixel((2, 2), 128)
        with self.assertRaisesRegex(ValueError, "EMPTY_OR_NON_BINARY_MASK"):
            soft._composite(source, candidate, editable, protected, 3)

    def test_report_repeats_without_modifying_original_or_granting_approval(self):
        report = soft.report()
        self.assertEqual(report, soft.report())
        self.assertEqual(len(report["cases"]), 27)
        self.assertEqual(sum(x["qa_status"] == "REQUIRES_REVIEW" for x in report["cases"]), 9)
        for row in report["cases"]:
            self.assertTrue(row["source_unchanged"])
            self.assertFalse(row["identity_verified"])
            self.assertFalse(row["release_approved"])
            self.assertFalse(row["execution_authorized"])
