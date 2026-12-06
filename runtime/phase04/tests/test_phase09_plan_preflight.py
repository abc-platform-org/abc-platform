import unittest
from unittest.mock import patch

from experiments.phase05_profiles.build_pilot_preview import build_graph
from experiments.phase07_visual import fixture_intake as media
from experiments.phase07_visual.visual_fixture_flow import VisualFixtureIntake
from experiments.phase08_history.selective_refinement import SelectiveHistory
from experiments.phase09_review import plan_preflight as pre

SCOPE = ("fixture:tenant", "fixture:session")


class PlanPreflightTests(unittest.TestCase):
    def setUp(self):
        self.lab = VisualFixtureIntake()
        self.g = self.lab.grant(SCOPE, media.PURPOSES)
        original = self.lab.capture(SCOPE, self.g, "visual")
        ticket = self.lab.begin(SCOPE, self.g, original["original_id"])
        preview = self.lab.finish(SCOPE, self.g, ticket)
        self.history = SelectiveHistory(self.lab, SCOPE, self.g, preview["preview_id"])
        self.node = self.history.refine(self.history.checkpoint(), "left", "raise_red")
        self.receipts = [n["review_receipt"] for n in build_graph()["nodes"].values()
                         if "review_receipt" in n]

    def lock(self):
        return self.history.lock(self.history.checkpoint())

    def test_locked_look_and_canonical_receipt_report_missing_evidence_only(self):
        cp = self.lock()
        a = pre.preflight(self.history, cp, self.receipts[0])
        self.assertEqual(a, pre.preflight(self.history, cp, self.receipts[0]))
        self.assertEqual(a["provenance"]["preview_sha256"], self.node.preview_sha256)
        self.assertEqual(a["provenance"]["consultation_receipt_sha256"], self.receipts[0]["receipt_sha256"])
        self.assertIs(a["provenance"]["shared_session_verified"], False)
        self.assertIn("NO_SHARED_SESSION_BINDING", a["blocking_unknowns"])
        self.assertIn("NO_APPROVED_VERSION_BOUND_SOP", a["blocking_unknowns"])
        self.assertEqual(a["feasibility_status"], "UNKNOWN")
        for key in ("professional_sop", "technical_plan"):
            self.assertIsNone(a[key])
        for key in ("specialist_validated", "salon_handoff_authorized", "execution_authorized"):
            self.assertIs(a[key], False)

    def test_unlocked_and_stale_selections_are_denied(self):
        old = self.history.checkpoint()
        with self.assertRaisesRegex(media.Denied, "LOCKED_SELECTION_REQUIRED"):
            pre.preflight(self.history, old, self.receipts[0])
        self.lock()
        with self.assertRaisesRegex(media.Denied, "STALE_SELECTION"):
            pre.preflight(self.history, old, self.receipts[0])

    def test_consent_withdrawal_or_recapture_invalidates_selection(self):
        for action, code in (("revoke", "CONSENT_REQUIRED"), ("recapture", "PREVIEW_UNAVAILABLE")):
            with self.subTest(action=action):
                self.setUp()
                cp = self.lock()
                if action == "revoke":
                    self.lab.revoke(SCOPE, self.g)
                else:
                    self.lab.capture(SCOPE, self.g, "visual")
                with self.assertRaisesRegex(media.Denied, code):
                    pre.preflight(self.history, cp, self.receipts[0])

    def test_all_six_receipts_change_binding_without_granting_authority(self):
        cp = self.lock()
        results = [pre.preflight(self.history, cp, r) for r in self.receipts]
        self.assertEqual(len({r["binding_sha256"] for r in results}), 6)
        self.assertTrue(all(r["technical_plan"] is None and not r["execution_authorized"]
                            for r in results))

    def test_edited_receipt_or_upstream_approval_claim_is_refused(self):
        cp = self.lock()
        with self.assertRaisesRegex(ValueError, "RECEIPT_REPLAY_MISMATCH"):
            pre.preflight(self.history, cp, self.receipts[0] | {"human_review_attested": True})
        real = pre.decision.replay(self.receipts[0])
        with patch.object(pre.decision, "replay", return_value=real | {"downstream_dispatch_authorized": True}):
            with self.assertRaisesRegex(media.Denied, "UNEXPECTED_UPSTREAM_AUTHORITY"):
                pre.preflight(self.history, cp, self.receipts[0])

    def test_revocation_during_evidence_replay_rejects_late_diagnostic(self):
        cp = self.lock()
        replay = pre.decision.replay
        def delayed(receipt):
            result = replay(receipt)
            self.lab.revoke(SCOPE, self.g)
            return result
        with patch.object(pre.decision, "replay", side_effect=delayed):
            with self.assertRaisesRegex(media.Denied, "CONSENT_REQUIRED"):
                pre.preflight(self.history, cp, self.receipts[0])
