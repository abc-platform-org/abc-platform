from datetime import date, datetime
from unittest import TestCase

from experiments.phase07_visual.fixture_intake import Denied, PURPOSES
from experiments.phase07_visual.visual_fixture_flow import VisualFixtureIntake
from experiments.phase08_history.selective_refinement import SelectiveHistory
from experiments.phase09_review.bound_session_review import FixtureSessionReview
from experiments.phase09_review.prerequisite_review import CAPABILITIES, FixturePrerequisiteReview
from experiments.phase05_profiles.build_pilot_preview import build_graph

SCOPE=("fixture:tenant","fixture:session")
TODAY=date(2026,12,6)


class PrerequisiteTests(TestCase):
    def setUp(self):
        self.lab=VisualFixtureIntake()
        self.g=self.lab.grant(SCOPE,PURPOSES)
        original=self.lab.capture(SCOPE,self.g,"visual")
        t=self.lab.begin(SCOPE,self.g,original["original_id"])
        pv=self.lab.finish(SCOPE,self.g,t)
        h=SelectiveHistory(self.lab,SCOPE,self.g,pv["preview_id"])
        self.flow=FixtureSessionReview(h)
        self.histories=[n["history"] for n in build_graph()["nodes"].values() if "review_receipt" in n]
        ticket=self.flow.record_consultation(self.histories[0])
        h.refine(h.checkpoint(),"left","raise_red")
        self.cp=h.lock(h.checkpoint())
        self.review=self.flow.prepare(ticket,self.cp)
        self.gate=FixturePrerequisiteReview(self.flow)

    def evaluate(self, version="fixture:v1", caps=CAPABILITIES, now=TODAY):
        return self.gate.evaluate(self.review,version,caps,now)

    def accepted(self):
        return self.gate.prepare(self.review,"fixture:v1",CAPABILITIES,TODAY)

    def test_unknown_missing_future_and_expired_sop_are_blocked(self):
        for current, code in ((None,"FIXTURE_SOP_MISSING_OR_UNKNOWN"),
                              ("fixture:unknown","FIXTURE_SOP_MISSING_OR_UNKNOWN"),
                              ("fixture:v0","FIXTURE_SOP_OUTSIDE_VALIDITY"),
                              ("fixture:v2","FIXTURE_SOP_OUTSIDE_VALIDITY")):
            with self.subTest(sop=current):
                r=self.evaluate(current)
                self.assertIn(code,r["issues"])
                self.assertEqual(r["status"],"FIXTURE_PREREQUISITES_BLOCKED")

    def test_names_missing_fixture_capabilities(self):
        absent={"fixture:station","fixture:stop-check"}
        r=self.evaluate(caps=CAPABILITIES-absent)
        self.assertEqual(r["missing_capabilities"],sorted(absent))
        self.assertEqual(r["issues"],["FIXTURE_CAPABILITY_MISSING"])
        with self.assertRaisesRegex(Denied,"FIXTURE_PREREQUISITES_BLOCKED"):
            self.gate.prepare(self.review,"fixture:v1",CAPABILITIES-absent,TODAY)

    def test_valid_fixture_cannot_authorize_plan_or_handoff(self):
        token=self.accepted()
        r=self.gate.reopen(token,"fixture:v1",CAPABILITIES,TODAY)
        self.assertEqual(r,self.evaluate())
        self.assertEqual(r["status"],"READY_FOR_SYNTHETIC_REVIEW_ONLY")
        self.assertIsNone(r["technical_plan"])
        self.assertIn("NO_APPROVED_VERSION_BOUND_SOP",r["operational_blockers"])
        for key in ("specialist_validated","salon_handoff_authorized","execution_authorized"):
            self.assertIs(r[key],False)

    def test_version_or_inventory_change_invalidates_prior_review(self):
        for version,caps,today in (("fixture:v2",CAPABILITIES,date(2026,12,8)),
                                   ("fixture:v1",CAPABILITIES-{"fixture:station"},TODAY)):
            token=self.accepted()
            with self.assertRaisesRegex(Denied,"PREREQUISITE_REVIEW_STALE"):
                self.gate.reopen(token,version,caps,today)
            with self.assertRaisesRegex(Denied,"NOT_CURRENT"):
                self.gate.reopen(token,"fixture:v1",CAPABILITIES,TODAY)

    def test_expiry_and_withdrawal_prevent_reopen(self):
        token=self.accepted()
        with self.assertRaisesRegex(Denied,"PREREQUISITE_REVIEW_STALE"):
            self.gate.reopen(token,"fixture:v1",CAPABILITIES,date(2026,12,8))
        token=self.accepted()
        self.lab.revoke(SCOPE,self.g)
        with self.assertRaisesRegex(Denied,"CONSENT_REQUIRED"):
            self.gate.reopen(token,"fixture:v1",CAPABILITIES,TODAY)

    def test_recapture_and_receipt_replacement_prevent_reopen(self):
        token=self.accepted()
        self.flow.record_consultation(self.histories[1])
        with self.assertRaisesRegex(Denied,"REVIEW_NOT_CURRENT"):
            self.gate.reopen(token,"fixture:v1",CAPABILITIES,TODAY)
        self.setUp()
        token=self.accepted()
        self.lab.capture(SCOPE,self.g,"visual")
        with self.assertRaisesRegex(Denied,"PREVIEW_UNAVAILABLE"):
            self.gate.reopen(token,"fixture:v1",CAPABILITIES,TODAY)

    def test_untrusted_capability_and_wrong_clock_type_refused(self):
        with self.assertRaisesRegex(Denied,"FIXTURE_INVENTORY_REQUIRED"):
            self.evaluate(caps=frozenset({"real:notation"}))
        with self.assertRaisesRegex(Denied,"FIXTURE_DATE_REQUIRED"):
            self.evaluate(now=datetime(2026,12,6))
