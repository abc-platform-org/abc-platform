from dataclasses import replace
from datetime import date
import json
from pathlib import Path
from unittest import TestCase

from experiments.phase06_review.offline_decision_trace import digest
from experiments.phase07_visual.fixture_intake import Denied
from experiments.phase09_review.prerequisite_review import FixturePrerequisiteReview
from experiments.phase09_review.rehearse_lifecycle import SCOPE, fixture, rehearsal
from experiments.phase09_review.review_lifecycle import create_case_fixture


class ReviewLifecycleTests(TestCase):
    def setUp(self):
        self.lab, self.generation, self.flow, self.cp, self.answers, self.inputs = fixture()
        self.case, self.author, self.reviewer = create_case_fixture(FixturePrerequisiteReview(self.flow))
        self.ticket = self.case.submit(self.author, self.inputs)

    def approve(self):
        return self.case.decide(self.reviewer, self.ticket, self.inputs,
                                "APPROVE", "FIXTURE_CHECKS_MATCHED")

    def test_happy_path_never_emits_a_plan_or_authorization(self):
        doc = self.approve()
        self.assertEqual(doc["state"], "APPROVED_SIMULATION_ONLY")
        self.assertIsNone(doc["technical_plan"])
        for key in ("specialist_validated", "execution_authorized", "salon_handoff_authorized"):
            self.assertIs(doc[key], False)
        with self.assertRaisesRegex(Denied, "CASE_NOT_REVIEWABLE"):
            self.approve()

    def test_submitter_and_other_case_cannot_act_as_specialist(self):
        other, _, other_reviewer = create_case_fixture(FixturePrerequisiteReview(self.flow))
        for actor in (self.author, other_reviewer, object()):
            with self.assertRaisesRegex(Denied, "INDEPENDENT_FIXTURE_REVIEWER_REQUIRED"):
                self.case.decide(actor, self.ticket, self.inputs, "APPROVE", "FIXTURE_CHECKS_MATCHED")
        with self.assertRaisesRegex(Denied, "FIXTURE_SUBMITTER_REQUIRED"):
            other.submit(other_reviewer, self.inputs)
        self.assertEqual(self.case.status(self.ticket, self.inputs)["state"], "UNDER_REVIEW")

    def test_forged_ticket_and_unrecognized_reason_never_change_audit(self):
        with self.assertRaisesRegex(Denied, "CASE_REVISION_NOT_CURRENT"):
            self.case.decide(self.reviewer, object(), self.inputs, "APPROVE", "FIXTURE_CHECKS_MATCHED")
        with self.assertRaisesRegex(Denied, "INVALID_REASON"):
            self.case.decide(self.reviewer, self.ticket, self.inputs, "APPROVE", "unverified")
        with self.assertRaisesRegex(Denied, "UNKNOWN_DECISION"):
            self.case.decide(self.reviewer, self.ticket, self.inputs, "EXECUTE", "FIXTURE_CHECKS_MATCHED")
        self.assertEqual(len(self.case.status(self.ticket, self.inputs)["audit"]), 1)

    def test_safety_stop_and_uncertainty_never_accept_approval(self):
        for state, decision, reason, expected in (
                ("STOP_FIXTURE", "REJECT", "FIXTURE_STOP_REQUIRED", "REJECTED"),
                ("UNKNOWN_FIXTURE", "RETURN", "FIXTURE_CHANGES_NEEDED", "RETURNED_FOR_CHANGES")):
            with self.subTest(state=state):
                c, a, r = create_case_fixture(FixturePrerequisiteReview(self.flow))
                inputs = replace(self.inputs, safety=state)
                t = c.submit(a, inputs)
                with self.assertRaisesRegex(Denied, "FIXTURE_SAFETY_NOT_CLEAR"):
                    c.decide(r, t, inputs, "APPROVE", "FIXTURE_CHECKS_MATCHED")
                self.assertEqual(c.decide(r, t, inputs, decision, reason)["state"], expected)
                if state == "STOP_FIXTURE":
                    with self.assertRaisesRegex(Denied, "CASE_NOT_OPEN_FOR_RESUBMISSION"):
                        c.submit(a, replace(inputs, safety="CLEAR_FIXTURE"))

    def test_return_requires_material_revision_and_keeps_prior_audit(self):
        self.case.decide(self.reviewer, self.ticket, self.inputs, "RETURN", "FIXTURE_CHANGES_NEEDED")
        with self.assertRaisesRegex(Denied, "NO_MATERIAL_REVISION"):
            self.case.submit(self.author, self.inputs)
        receipt = self.flow.record_consultation(self.answers[1])
        revised = replace(self.inputs, prior_review=self.flow.prepare(receipt, self.cp))
        fresh = self.case.submit(self.author, revised)
        with self.assertRaisesRegex(Denied, "CASE_REVISION_NOT_CURRENT"):
            self.case.status(self.ticket, revised)
        doc = self.case.decide(self.reviewer, fresh, revised, "APPROVE", "FIXTURE_CHECKS_MATCHED")
        self.assertEqual([x["state"] for x in doc["audit"]],
                         ["UNDER_REVIEW", "RETURNED_FOR_CHANGES", "UNDER_REVIEW", "APPROVED_SIMULATION_ONLY"])
        self.assertNotEqual(doc["audit"][1]["binding_sha256"], doc["binding_sha256"])

    def test_prerequisites_cannot_be_skipped_at_submission(self):
        case, author, _ = create_case_fixture(FixturePrerequisiteReview(self.flow))
        for bad in (replace(self.inputs, sop_version=None),
                    replace(self.inputs, capabilities=frozenset())):
            with self.assertRaisesRegex(Denied, "PREREQUISITES_NOT_CURRENT"):
                case.submit(author, bad)

    def test_sop_inventory_and_safety_changes_invalidate_approval_permanently(self):
        for modify, reason in (
                ({"sop_version":"fixture:v2", "as_of":date(2026,12,8)}, "VERSION_OR_EVIDENCE_CHANGED"),
                ({"capabilities":frozenset()}, "PREREQUISITES_NOT_CURRENT"),
                ({"safety":"STOP_FIXTURE"}, "VERSION_OR_EVIDENCE_CHANGED")):
            with self.subTest(modify=modify):
                self.setUp()
                self.approve()
                row = self.case.status(self.ticket, replace(self.inputs, **modify))
                self.assertEqual(row["state"], "INVALIDATED")
                self.assertEqual(row["audit"][-1]["reason"], reason)
                self.assertEqual(self.case.status(self.ticket, self.inputs)["state"], "INVALIDATED")

    def test_expiry_or_consent_withdrawal_invalidate_prior_decision(self):
        self.approve()
        changed = replace(self.inputs, as_of=date(2026,12,8))
        self.assertEqual(self.case.status(self.ticket, changed)["state"], "INVALIDATED")
        self.setUp()
        self.approve()
        self.lab.revoke(SCOPE,self.generation)
        self.assertEqual(self.case.status(self.ticket,self.inputs)["audit"][-1]["reason"], "CONSENT_REQUIRED")

    def test_recapture_and_replaced_consultation_invalidate_prior_decision(self):
        self.approve()
        self.lab.capture(SCOPE,self.generation,"visual")
        self.assertEqual(self.case.status(self.ticket,self.inputs)["audit"][-1]["reason"], "PREVIEW_UNAVAILABLE")
        self.setUp()
        self.approve()
        self.flow.record_consultation(self.answers[1])
        self.assertEqual(self.case.status(self.ticket,self.inputs)["audit"][-1]["reason"],
                         "REVIEW_NOT_CURRENT_IN_FIXTURE_SESSION")

    def test_reviewer_withdrawal_invalidates_and_blocks_further_decisions(self):
        self.approve()
        with self.assertRaisesRegex(Denied, "INDEPENDENT_FIXTURE_REVIEWER_REQUIRED"):
            self.case.withdraw_reviewer(self.author)
        self.case.withdraw_reviewer(self.reviewer)
        self.assertEqual(self.case.status(self.ticket,self.inputs)["audit"][-1]["reason"],
                         "FIXTURE_REVIEW_ROLE_WITHDRAWN")
        with self.assertRaisesRegex(Denied, "INDEPENDENT_FIXTURE_REVIEWER_REQUIRED"):
            self.approve()

    def test_audit_is_a_snapshot_and_chain_is_verifiable(self):
        doc = self.approve()
        doc["audit"][0]["reason"] = "modified copy"
        updated = self.case.status(self.ticket,self.inputs)["audit"]
        previous = None
        for number, event in enumerate(updated,1):
            self.assertEqual(event["sequence"],number)
            self.assertEqual(event["previous_sha256"],previous)
            previous = digest({k:v for k,v in event.items() if k!="event_sha256"})
            self.assertEqual(event["event_sha256"],previous)

    def test_saved_machine_evidence_reproduces_all_outcomes(self):
        p=Path(__file__).resolve().parents[3]/"governance/abc_phase09_review_lifecycle.v1.review.json"
        live=rehearsal()
        self.assertEqual(live,json.loads(p.read_bytes()))
        self.assertEqual({k:v["state"] for k,v in live["cases"].items()},
                         {"approved":"APPROVED_SIMULATION_ONLY",
                          "invalidated_by_sop_change":"INVALIDATED","rejected":"REJECTED",
                          "returned":"RETURNED_FOR_CHANGES",
                          "resubmitted_and_reviewed":"APPROVED_SIMULATION_ONLY"})
        for report in live["cases"].values():
            self.assertFalse(report["execution_authorized"])
            self.assertFalse(report["salon_handoff_authorized"])
