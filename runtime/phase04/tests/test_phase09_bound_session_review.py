from unittest import TestCase

from experiments.phase05_profiles.build_pilot_preview import build_graph
from experiments.phase07_visual import fixture_intake as media
from experiments.phase07_visual.visual_fixture_flow import VisualFixtureIntake
from experiments.phase08_history.selective_refinement import SelectiveHistory
from experiments.phase09_review.bound_session_review import FixtureSessionReview

SCOPE_A = ("fixture:tenant", "fixture:session-a")
SCOPE_B = ("fixture:tenant", "fixture:session-b")


class BoundSessionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nodes = [n for n in build_graph()["nodes"].values() if "review_receipt" in n]

    def setUp(self):
        self.lab = VisualFixtureIntake()
        self.g, self.h, self.flow = self.setup_flow(SCOPE_A)

    def setup_flow(self, scope):
        g = self.lab.grant(scope, media.PURPOSES)
        o = self.lab.capture(scope, g, "visual")
        pv = self.lab.finish(scope, g, self.lab.begin(scope, g, o["original_id"]))
        h = SelectiveHistory(self.lab, scope, g, pv["preview_id"])
        return g, h, FixtureSessionReview(h)

    @staticmethod
    def select(history):
        history.refine(history.checkpoint(), "left", "raise_red")
        return history.lock(history.checkpoint())

    def prepare(self):
        ticket = self.flow.record_consultation(self.nodes[0]["history"])
        cp = self.select(self.h)
        return cp, self.flow.prepare(ticket, cp)

    def test_same_session_yields_review_only_and_exact_pins(self):
        cp, token = self.prepare()
        a = self.flow.report(token)
        self.assertEqual(a, self.flow.report(token))
        self.assertEqual(a["status"], "READY_FOR_SYNTHETIC_REVIEW_ONLY")
        p = a["provenance"]
        self.assertTrue(p["fixture_session_link_verified"])
        self.assertFalse(p["real_session_verified"])
        self.assertEqual(p["version"], cp.selected_id)
        self.assertEqual(p["consultation_receipt_sha256"], self.nodes[0]["review_receipt"]["receipt_sha256"])
        self.assertIn("NO_VERIFIED_REAL_SESSION", a["blocking_unknowns"])
        self.assertIn("NO_APPROVED_VERSION_BOUND_SOP", a["blocking_unknowns"])
        self.assertIsNone(a["technical_plan"])
        self.assertIsNone(a["professional_sop"])
        for key in ("specialist_validated", "salon_handoff_authorized", "execution_authorized"):
            self.assertIs(a[key], False)

    def test_foreign_session_handles_cannot_be_reused(self):
        ticket = self.flow.record_consultation(self.nodes[0]["history"])
        token = self.flow.prepare(ticket, self.select(self.h))
        _, other_h, other = self.setup_flow(SCOPE_B)
        other.record_consultation(self.nodes[0]["history"])
        cp = self.select(other_h)
        with self.assertRaisesRegex(media.Denied, "CONSULTATION_NOT_CURRENT_IN_FIXTURE_SESSION"):
            other.prepare(ticket, cp)
        with self.assertRaisesRegex(media.Denied, "REVIEW_NOT_CURRENT_IN_FIXTURE_SESSION"):
            other.report(token)

    def test_other_history_checkpoint_fails_even_with_identical_visible_counters(self):
        own_ticket = self.flow.record_consultation(self.nodes[0]["history"])
        own = self.select(self.h)
        _, h, _ = self.setup_flow(SCOPE_B)
        foreign = self.select(h)
        self.assertEqual((own.generation, own.active_id, own.selected_id),
                         (foreign.generation, foreign.active_id, foreign.selected_id))
        with self.assertRaisesRegex(media.Denied, "STALE_SELECTION"):
            self.flow.prepare(own_ticket, foreign)

    def test_old_or_unlocked_selection_does_not_pass(self):
        t = self.flow.record_consultation(self.nodes[0]["history"])
        old = self.h.checkpoint()
        with self.assertRaisesRegex(media.Denied, "LOCKED_SELECTION_REQUIRED"):
            self.flow.prepare(t, old)
        self.select(self.h)
        with self.assertRaisesRegex(media.Denied, "STALE_SELECTION"):
            self.flow.prepare(t, old)

    def test_replacement_receipt_invalidates_old_handles_and_changes_hash(self):
        old_receipt = self.flow.record_consultation(self.nodes[0]["history"])
        cp = self.select(self.h)
        old_review = self.flow.prepare(old_receipt, cp)
        digest = self.flow.report(old_review)["binding_sha256"]
        new_receipt = self.flow.record_consultation(self.nodes[1]["history"])
        with self.assertRaisesRegex(media.Denied, "CONSULTATION_NOT_CURRENT_IN_FIXTURE_SESSION"):
            self.flow.prepare(old_receipt, cp)
        with self.assertRaisesRegex(media.Denied, "REVIEW_NOT_CURRENT_IN_FIXTURE_SESSION"):
            self.flow.report(old_review)
        self.assertNotEqual(digest, self.flow.report(self.flow.prepare(new_receipt, cp))["binding_sha256"])

    def test_unbound_receipt_and_opaque_handle_forgery_are_rejected(self):
        with self.assertRaisesRegex(media.Denied, "FIXTURE_ANSWERS_REQUIRED"):
            self.flow.record_consultation(self.nodes[0]["review_receipt"])
        with self.assertRaisesRegex(media.Denied, "REVIEW_NOT_CURRENT_IN_FIXTURE_SESSION"):
            self.flow.report(object())

    def test_revocation_invalidates_a_prepared_review(self):
        _, token = self.prepare()
        self.lab.revoke(SCOPE_A, self.g)
        with self.assertRaisesRegex(media.Denied, "CONSENT_REQUIRED"):
            self.flow.report(token)

    def test_recapture_invalidates_a_prepared_review(self):
        _, token = self.prepare()
        self.lab.capture(SCOPE_A, self.g, "visual")
        with self.assertRaisesRegex(media.Denied, "PREVIEW_UNAVAILABLE"):
            self.flow.report(token)
