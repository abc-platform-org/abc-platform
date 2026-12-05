import hashlib
from unittest import TestCase
from unittest.mock import patch

from experiments.phase07_visual import fixture_intake as intake
from experiments.phase07_visual import hairline_proxies as proxies, soft_edge as soft
from experiments.phase07_visual import visual_fixture_flow as flow

A = ("fixture:tenant-a", "fixture:session")
B = ("fixture:tenant-b", "fixture:session")


class VisualFixtureFlowTests(TestCase):
    def setUp(self):
        self.lab = flow.VisualFixtureIntake()
        self.g = self.lab.grant(A, intake.PURPOSES)

    def start(self):
        original = self.lab.capture(A, self.g, "visual")
        self.assertEqual(original["state"], "FIXTURE_ACCEPTED")
        return original, self.lab.begin(A, self.g, original["original_id"])

    def test_exact_private_preview_matches_checked_soft_composite(self):
        original, ticket = self.start()
        result = self.lab.finish(A, self.g, ticket)
        source, candidate, mask, protected = proxies.fixture("swept", "mid")
        expected, _ = soft._composite(source, candidate, mask, protected, 3)
        self.assertEqual(original["sha256"], hashlib.sha256(source.tobytes()).hexdigest())
        self.assertEqual(result["sha256"], hashlib.sha256(expected.tobytes()).hexdigest())
        self.assertEqual(result["derived_from"], original["original_id"])
        self.assertFalse(result["release_authorized"])
        self.assertEqual(result["state"], "SYNTHETIC_PRIVATE_ONLY")
        self.assertEqual(self.lab.preview_metadata(A, self.g, result["preview_id"]), result)
        g = self.lab.grant(B, intake.PURPOSES)
        with self.assertRaisesRegex(intake.Denied, "PREVIEW_UNAVAILABLE"):
            self.lab.preview_metadata(B, g, result["preview_id"])

    def test_one_protected_pixel_change_fails_audit_without_storing_output(self):
        _, ticket = self.start()
        real_composite = soft._composite

        def corrupted(*args):
            output, alpha = real_composite(*args)
            r, g, b = output.getpixel((24, 36))
            output.putpixel((24, 36), (r ^ 1, g, b))
            return output, alpha

        with patch.object(soft, "_composite", side_effect=corrupted):
            with self.assertRaisesRegex(intake.Denied, "VISUAL_QA_FAILED"):
                self.lab.finish(A, self.g, ticket)
        self.assertFalse(self.lab._sessions[A].previews)
        with self.assertRaisesRegex(intake.Denied, "NO_CURRENT_TICKET"):
            self.lab.finish(A, self.g, ticket)

    def test_revoke_before_finish_does_not_invoke_renderer(self):
        _, ticket = self.start()
        self.lab.revoke(A, self.g)
        with patch.object(self.lab, "_produce") as producer:
            with self.assertRaisesRegex(intake.Denied, "CONSENT_REQUIRED"):
                self.lab.finish(A, self.g, ticket)
            producer.assert_not_called()

    def test_late_output_after_revocation_or_recapture_is_not_stored(self):
        for invalidation in ("revoke", "recapture"):
            with self.subTest(invalidation=invalidation):
                self.g = self.lab.grant(A, intake.PURPOSES)
                _, ticket = self.start()
                original_produce = self.lab._produce

                def produce_and_invalidate(source):
                    pixels = original_produce(source)
                    if invalidation == "revoke":
                        self.lab.revoke(A, self.g)
                    else:
                        self.lab.capture(A, self.g, "visual")
                    return pixels

                with patch.object(self.lab, "_produce", side_effect=produce_and_invalidate):
                    with self.assertRaisesRegex(intake.Denied, "CONSENT_REQUIRED|NOT_CURRENT_ORIGINAL"):
                        self.lab.finish(A, self.g, ticket)
                self.assertFalse(self.lab._sessions[A].previews)

    def test_plain_grid_cannot_be_published_by_the_visual_fixture_route(self):
        original = self.lab.capture(A, self.g, "clear")
        ticket = self.lab.begin(A, self.g, original["original_id"])
        with self.assertRaisesRegex(intake.Denied, "VISUAL_SOURCE_MISMATCH"):
            self.lab.finish(A, self.g, ticket)
        self.assertFalse(self.lab._sessions[A].previews)
