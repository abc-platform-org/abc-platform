"""Behavior and reproducibility controls for the offline qualification pack."""
import json
import unittest
from itertools import product
from unittest.mock import patch

from experiments.phase07_visual import studio_qualification as pack


class StudioQualificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = pack.build_report()

    def test_all_combinations_have_both_variants_and_no_protected_changes(self):
        cases = self.report["observations"]
        axes = (pack.ILLUMINATION, pack.POSITION, pack.SWATCH, pack.TEXTURE)
        expected = set(product(*([value[0] for value in axis] for axis in axes), pack.PALETTES))
        actual = {(*case["axes"], case["variant"]) for case in cases}
        self.assertEqual(len(cases), 162)
        self.assertEqual(len(actual), len(cases))
        self.assertEqual(actual, expected)
        self.assertEqual(len({case["source_digest"] for case in cases}), 81)
        for case in cases:
            self.assertEqual((case["outside"], case["protected"]), (0, 0))
            self.assertGreaterEqual(case["inside"], 1)
            self.assertEqual(case["status"], "REQUIRES_REVIEW")

    def test_pinned_report_has_no_authority_and_all_expected_controls(self):
        pinned = json.loads(pack.REPORT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(pack.summarize(self.report), pinned)
        self.assertIs(pinned["phase_07_accepted"], False)
        self.assertIs(pinned["phase_08_entry_authorized"], False)
        self.assertEqual(
            {key: item["issues"] for key, item in pinned["intake_controls"].items()},
            {key: list(issues) for key, issues in pack.INTAKE_EXPECTED.items()},
        )
        self.assertEqual(
            {key: tuple(item["failures"]) for key, item in pinned["negative_controls"].items()},
            {
                "NO_EDIT": ("NO_EDIT_WITHIN_ALLOWED_REGION",),
                "OUTSIDE": ("LOCKED_REGION_PIXELS_CHANGED",),
                "PROTECTED": ("LOCKED_REGION_PIXELS_CHANGED", "PROTECTED_FACE_PIXELS_CHANGED"),
            },
        )

    def test_guard_rejects_an_apparent_review_that_claims_identity(self):
        source = pack.calibration_tile(pack.ILLUMINATION[0], pack.POSITION[0], pack.SWATCH[0], pack.TEXTURE[0])
        editable, protected = pack.calibration_masks()
        original_qa = pack.inspect_visual_fidelity

        def overclaimed_observation(**images):
            return {**original_qa(**images), "identity_verified": True}

        # A change to the QA report must never be promoted to identity evidence.
        with patch.object(pack, "inspect_visual_fidelity", side_effect=overclaimed_observation):
            with self.assertRaisesRegex(RuntimeError, "exceeded synthetic review authority"):
                pack._observe(source, source, editable, protected)

    def test_pinned_digest_covers_individual_observations(self):
        cases = list(self.report["observations"])
        cases[0] = {**cases[0], "output_digest": "0" * 64}
        self.assertNotEqual(
            pack.summarize(self.report)["observations_sha256"],
            pack.summarize({**self.report, "observations": cases})["observations_sha256"],
        )
