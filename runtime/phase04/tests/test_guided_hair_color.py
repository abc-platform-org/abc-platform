"""Synthetic qualification: validate actual displayed pixels separately from the mask."""
from dataclasses import replace
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from PIL import Image

from experiments.phase07_visual import guided_hair_color as engine, guided_hair_trials as lab


class GuidedHairColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = lab.build_report()

    def test_pinned_matrix_and_stop_controls(self):
        self.assertEqual(self.report, json.loads(lab.REPORT.read_bytes()))
        self.assertEqual(self.report["distinct_fixture_count"], 48)
        self.assertEqual(self.report["previews"], 96)
        self.assertEqual(self.report["max_false_positive_pixels"], 0)
        self.assertEqual(len(self.report["stop_controls"]), 5)
        self.assertIs(self.report["phase_07_accepted"], False)

    def test_no_change_beyond_independently_known_region(self):
        source,guide,truth,locks = lab.fixture("FRINGE","SILVER","MIXED","LILAC")
        before = source.tobytes()
        for variant in engine.PALETTES:
            result = engine.trial(source,guide,variant=variant)
            self.assertEqual(result.status, "REVIEW_ONLY")
            self.assertFalse(result.identity_verified)
            self.assertFalse(result.customer_release_authorized)
            with Image.open(BytesIO(result.preview_png)) as output:
                rendered = output.tobytes()
            for i,(eligible,locked) in enumerate(zip(truth.tobytes(),locks.tobytes(),strict=True)):
                if not eligible or locked:
                    self.assertEqual(before[i*3:(i+1)*3],rendered[i*3:(i+1)*3])
            self.assertEqual(source.tobytes(), before)
            self.assertGreater(result.changed_inside, 0)

    def test_guidance_changes_the_region_not_a_fixed_oval(self):
        one, guide_one, _, _ = lab.fixture("CROP","DARK","SHADE","TEAL")
        two, guide_two, _, _ = lab.fixture("WAVES","DARK","SHADE","TEAL")
        mask_one = engine.trial(one,guide_one).eligible_mask
        mask_two = engine.trial(two,guide_two).eligible_mask
        self.assertIsNotNone(mask_one)
        self.assertIsNotNone(mask_two)
        self.assertNotEqual(mask_one, mask_two)

    def test_decoded_guard_contains_a_compositor_fault(self):
        source,guide,_,_ = lab.fixture("CROP","DARK","SHADE","TEAL")
        compose = engine.Image.composite

        def corrupt(*args):
            output = compose(*args)
            r,g,b = output.getpixel((60,70))  # A definitely locked point in this fixture.
            output.putpixel((60,70),((r+1)%256,g,b))
            return output

        with patch.object(engine.Image,"composite",side_effect=corrupt):
            outcome = engine.trial(source,guide)
        self.assertEqual((outcome.status,outcome.reason),("REJECTED","PIXEL_GUARD_FAILED"))
        self.assertIsNone(outcome.preview_png)

    def test_stop_on_bad_dimensions_and_invalid_or_missing_guidance(self):
        source,guide,_,_ = lab.fixture("CROP","DARK","SHADE","TEAL")
        cases = ((source, replace(guide, locks=())), (source, replace(guide, hair_points=((True,50),(28,30)))),
                 (source, replace(guide, other_points=((300,50),(28,30)))),
                 (Image.new("RGB",(321,128)), guide), (source.convert("RGBA"),guide))
        for sample,hints in cases:
            outcome = engine.trial(sample,hints)
            self.assertEqual(outcome.status,"UNAVAILABLE")
            self.assertIsNone(outcome.preview_png)

    def test_unmarked_connected_distractor_is_reported_as_failure(self):
        failure = self.report["attached_distractor"]
        self.assertEqual(failure["independent_reference_result"], "FAIL")
        self.assertGreater(failure["review_required_candidate_had_false_positive_pixels"], 0)
        self.assertEqual(failure["with_background_hint"], "SAMPLES_INDISTINGUISHABLE")
