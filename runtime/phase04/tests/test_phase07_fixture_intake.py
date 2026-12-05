from hashlib import sha256
import unittest

from experiments.phase07_visual import fixture_intake as media

A = ("fixture:tenant-a", "fixture:session")
B = ("fixture:tenant-b", "fixture:session")
C = ("fixture:tenant-a", "fixture:other-session")


class FixtureIntakeTests(unittest.TestCase):
    def setUp(self):
        self.lab = media.FixtureIntake()
        self.g = self.lab.grant(A, media.PURPOSES)

    def capture(self, fixture="clear"):
        return self.lab.capture(A, self.g, fixture)

    def start(self):
        return self.lab.begin(A, self.g, self.capture()["original_id"])

    def test_bad_input_requires_recapture_without_storing_a_source(self):
        for fixture, reason in (("dark", "LIGHTING"), ("bright", "LIGHTING"),
                                ("flat", "LOW_CONTRAST")):
            with self.subTest(fixture=fixture):
                self.assertEqual(self.capture(fixture), {"state": "INPUT_INSUFFICIENT",
                                 "reason": reason, "next_action": "RECAPTURE", "original_id": None})
                with self.assertRaisesRegex(media.Denied, "NOT_CURRENT_ORIGINAL"):
                    self.lab.begin(A, self.g, None)
        self.assertEqual(self.capture()["state"], "FIXTURE_ACCEPTED")

    def test_fixture_scope_and_source_name_are_required(self):
        with self.assertRaisesRegex(media.Denied, "SYNTHETIC_SCOPE_REQUIRED"):
            self.lab.grant(("tenant", "session"), media.PURPOSES)
        with self.assertRaisesRegex(media.Denied, "SYNTHETIC_FIXTURE_REQUIRED"):
            self.capture("customer-photo.png")

    def test_capture_and_storage_purposes_are_enforced(self):
        for purposes in ({media.CAPTURE}, {media.CAPTURE, media.PROCESS}):
            g = self.lab.grant(B, purposes)
            source = self.lab.capture(B, g, "clear")
            with self.assertRaisesRegex(media.Denied, "CONSENT_REQUIRED"):
                self.lab.begin(B, g, source["original_id"])
        g = self.lab.grant(B, {media.PROCESS, media.STORE})
        with self.assertRaisesRegex(media.Denied, "CONSENT_REQUIRED"):
            self.lab.capture(B, g, "clear")

    def test_preview_is_separate_and_does_not_modify_original_bytes(self):
        original = self.capture()
        ticket = self.lab.begin(A, self.g, original["original_id"])
        preview = self.lab.finish(A, self.g, ticket)
        source = self.lab._sessions[A].originals[original["original_id"]]
        self.assertEqual(source.pixels, media.grid("clear"))
        self.assertEqual(original["sha256"], sha256(source.pixels).hexdigest())
        self.assertNotEqual(preview["sha256"], original["sha256"])
        self.assertNotEqual(preview["preview_id"], original["original_id"])
        self.assertEqual(preview["derived_from"], original["original_id"])
        self.assertFalse(preview["release_authorized"])
        with self.assertRaisesRegex(media.Denied, "NO_CURRENT_TICKET"):
            self.lab.finish(A, self.g, ticket)

    def test_other_tenant_or_session_has_no_access(self):
        ticket = self.start()
        preview = self.lab.finish(A, self.g, ticket)
        for scope in (B, C):
            g = self.lab.grant(scope, media.PURPOSES)
            with self.assertRaisesRegex(media.Denied, "PREVIEW_UNAVAILABLE"):
                self.lab.preview_metadata(scope, g, preview["preview_id"])
            with self.assertRaisesRegex(media.Denied, "NOT_CURRENT_ORIGINAL"):
                self.lab.begin(scope, g, preview["derived_from"])

    def test_revocation_denies_pending_and_private_output_even_after_regrant(self):
        preview = self.lab.finish(A, self.g, self.start())
        pending = self.lab.begin(A, self.g, preview["derived_from"])
        self.lab.revoke(A, self.g)
        with self.assertRaisesRegex(media.Denied, "CONSENT_REQUIRED"):
            self.lab.finish(A, self.g, pending)
        with self.assertRaisesRegex(media.Denied, "CONSENT_REQUIRED"):
            self.lab.preview_metadata(A, self.g, preview["preview_id"])
        new = self.lab.grant(A, media.PURPOSES)
        with self.assertRaisesRegex(media.Denied, "STALE_CONSENT"):
            self.lab.finish(A, self.g, pending)
        with self.assertRaisesRegex(media.Denied, "NO_CURRENT_TICKET"):
            self.lab.finish(A, new, pending)
        with self.assertRaisesRegex(media.Denied, "PREVIEW_UNAVAILABLE"):
            self.lab.preview_metadata(A, new, preview["preview_id"])

    def test_recapture_invalidates_old_job_even_if_new_capture_fails(self):
        for replacement in ("dark", "alternate"):
            ticket = self.start()
            self.capture(replacement)
            with self.assertRaisesRegex(media.Denied, "NO_CURRENT_TICKET"):
                self.lab.finish(A, self.g, ticket)
