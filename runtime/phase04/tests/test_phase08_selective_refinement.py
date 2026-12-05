from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from experiments.phase07_visual import fixture_intake as intake, locked_pixels as hard
from experiments.phase07_visual.visual_fixture_flow import VisualFixtureIntake
from experiments.phase08_history import selective_refinement as sr

SCOPE = ("fixture:tenant", "fixture:session")


class SelectiveRefinementTests(TestCase):
    def setUp(self):
        self.lab = VisualFixtureIntake()
        self.g = self.lab.grant(SCOPE, intake.PURPOSES)
        original = self.lab.capture(SCOPE, self.g, "visual")
        ticket = self.lab.begin(SCOPE, self.g, original["original_id"])
        preview = self.lab.finish(SCOPE, self.g, ticket)
        self.history = sr.SelectiveHistory(self.lab, SCOPE, self.g, preview["preview_id"])
        self.root = self.history.versions()[0]

    def pixels(self, node):
        asset = self.lab._sessions[SCOPE].previews[node.preview_id]
        return Image.frombytes("RGB", hard.SIZE, asset.pixels)

    def refine(self, region, feature):
        return self.history.refine(self.history.checkpoint(), region, feature)

    def test_second_edit_preserves_prior_edit_original_and_unrelated_channels(self):
        root = self.pixels(self.root)
        left = self.refine("left", "raise_red")
        right = self.refine("right", "lower_red")
        first, final = self.pixels(left), self.pixels(right)
        self.assertEqual(right.parent_id, left.id)
        self.assertEqual(left.changes, (("left.red_gain", 11),))
        self.assertEqual(right.changes, (("right.red_gain", -11),))
        self.assertEqual(self.pixels(self.root).tobytes(), root.tobytes())
        for y in range(hard.SIZE[1]):
            for x in range(hard.SIZE[0]):
                p = x, y
                l = 12 <= x <= 17 and 12 <= y <= 15
                r = 31 <= x <= 36 and 12 <= y <= 15
                red, g, b = root.getpixel(p)
                self.assertEqual(first.getpixel(p), (min(255, red + 11) if l else red, g, b))
                self.assertEqual(final.getpixel(p),
                                 (min(255, red + 11) if l else max(0, red - 11) if r else red, g, b))
        self.assertFalse(self.lab.preview_metadata(SCOPE, self.g, right.preview_id)["release_authorized"])

    def test_backtracking_creates_branch_without_mutating_old_child(self):
        left = self.refine("left", "raise_red")
        old = self.pixels(left).tobytes()
        self.history.revert(self.history.checkpoint(), self.root.id)
        new = self.refine("right", "lower_red")
        self.assertEqual(new.parent_id, self.root.id)
        self.assertEqual(self.pixels(left).tobytes(), old)
        self.assertEqual(self.pixels(new).getpixel((13, 13)), self.pixels(self.root).getpixel((13, 13)))

    def test_refused_unscoped_request_is_not_persisted(self):
        for region, feature in (("face", "raise_red"), ("left", "reshape")):
            with self.assertRaisesRegex(intake.Denied, "UNSUPPORTED_REGION_OR_FEATURE"):
                self.refine(region, feature)
        with self.assertRaisesRegex(intake.Denied, "USE_SCOPED_REFINEMENT"):
            self.history.append(self.history.checkpoint(), self.root.preview_id)
        self.assertEqual(len(self.history.versions()), 1)
        self.assertEqual(len(self.lab._sessions[SCOPE].previews), 1)

    def test_wrong_channel_or_protected_pixel_is_rejected_without_child(self):
        real = sr._render
        for point, channel, error in (((13, 13), 1, "UNEXPECTED_FEATURE_CHANGE"),
                                      ((24, 36), 0, "REFINEMENT_QA_FAILED")):
            def corrupt(*args):
                out = real(*args)
                px = list(out.getpixel(point))
                px[channel] ^= 1
                out.putpixel(point, tuple(px))
                return out
            with patch.object(sr, "_render", side_effect=corrupt):
                with self.assertRaisesRegex(intake.Denied, error):
                    self.refine("left", "raise_red")
        self.assertEqual(len(self.history.versions()), 1)
        self.assertEqual(len(self.lab._sessions[SCOPE].previews), 1)

    def test_stale_result_and_selected_version_do_not_write(self):
        cp = self.history.checkpoint()
        self.refine("right", "lower_red")
        with self.assertRaisesRegex(intake.Denied, "STALE_VERSION"):
            self.history.refine(cp, "left", "raise_red")
        self.history.lock(self.history.checkpoint())
        with self.assertRaisesRegex(intake.Denied, "SELECTED_VERSION_LOCKED"):
            self.refine("left", "raise_red")

    def test_revocation_during_render_refuses_late_output(self):
        real = sr._render

        def revoke(*args):
            out = real(*args)
            self.lab.revoke(SCOPE, self.g)
            return out

        with patch.object(sr, "_render", side_effect=revoke):
            with self.assertRaisesRegex(intake.Denied, "CONSENT_REQUIRED"):
                self.refine("left", "raise_red")
        self.assertFalse(self.lab._sessions[SCOPE].previews)
