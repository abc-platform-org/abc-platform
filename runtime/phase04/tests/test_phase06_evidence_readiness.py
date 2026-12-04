"""Exercise the local Phase 06 readiness contract, including its CLI exit codes."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from experiments.phase05_profiles.review_packet import _hash, build_packet
from experiments.phase06_review.evidence_readiness import RejectedEvidence, evaluate


HISTORY = [
    ["scalp_concern", "NOT_REPORTED"], ["observation_review_state", "RECORDED"],
    ["style_budget", "QUICK"], ["transition", "VISIBLE"],
]


def rehash(packet):
    packet.pop("receipt_sha256", None)
    packet["receipt_sha256"] = _hash(packet)
    return packet


class Phase06EvidenceReadinessTests(unittest.TestCase):
    def setUp(self):
        self.packet = build_packet(HISTORY)

    def test_valid_trace_checks_provenance_but_reports_four_unmet_requirements(self):
        report = evaluate(self.packet)
        self.assertEqual(report["status"], "BLOCKED_MISSING_EVIDENCE")
        self.assertTrue(report["upstream_consistency_verified"])
        self.assertEqual(report["upstream_receipt_sha256"], self.packet["receipt_sha256"])
        self.assertEqual(report["not_required_for_fixture_path"], ["edge_preference"])
        self.assertEqual(len(report["checked_inputs"]), 4)
        self.assertEqual(report["checked_inputs"][1]["provenance"], "SYNTHETIC_SPECIALIST_MARKER_ONLY")
        self.assertTrue(all(not row["verifies_real_fact"] for row in report["checked_inputs"]))
        self.assertEqual({row["code"] for row in report["missing_evidence"]}, {
            "VERIFIED_SPECIALIST_OBSERVATION", "APPROVED_SERVICE_PROFILE",
            "APPROVED_KNOWLEDGE_SOURCE", "INDEPENDENT_ACCEPTANCE",
        })
        self.assertFalse(report["human_review_attested"])
        self.assertFalse(report["production_release_allowed"])
        self.assertIsNone(report["recommended_action"])

    def test_missing_trace_and_non_object_are_rejected(self):
        for candidate in (None, [], {k:v for k,v in self.packet.items() if k!="answer_trace"}):
            with self.subTest(type=type(candidate)), self.assertRaises(RejectedEvidence):
                evaluate(candidate)

    def test_unsupported_schema_scope_or_family_are_rejected(self):
        for key, value in (("schema","abc.unknown"), ("scope","PRODUCTION"), ("service","nails")):
            candidate = {**self.packet, key:value}
            with self.subTest(key=key), self.assertRaisesRegex(RejectedEvidence,"UNSUPPORTED_RECEIPT"):
                evaluate(rehash(candidate))

    def test_rehashed_mutations_cannot_create_an_attestation_or_provenance(self):
        for key, value in (("human_review_attested",True), ("production_release_allowed",True),
                           ("recommended_action","not supported"), ("profile_file_sha256","bad")):
            candidate = {**self.packet, key:value}
            with self.subTest(key=key), self.assertRaisesRegex(RejectedEvidence,"RECEIPT_REPLAY_MISMATCH"):
                evaluate(rehash(candidate))
        changed = deepcopy(self.packet)
        changed["answer_trace"][1]["source"] = "REAL_SPECIALIST"
        with self.assertRaisesRegex(RejectedEvidence,"RECEIPT_REPLAY_MISMATCH"):
            evaluate(rehash(changed))

    def test_rehashed_unsafe_or_partial_trace_is_not_accepted(self):
        for change in ("unknown_concern","missing","reordered","contradiction"):
            candidate = deepcopy(self.packet)
            trace = candidate["answer_trace"]
            if change=="unknown_concern":
                trace[0]["value"]="UNKNOWN"
            elif change=="missing":
                trace.pop()
            elif change=="reordered":
                trace[0],trace[1]=trace[1],trace[0]
            else:
                trace.append({**trace[0],"value":"REPORTED"})
            with self.subTest(change=change), self.assertRaisesRegex(RejectedEvidence,"RECEIPT_REPLAY_MISMATCH"):
                evaluate(rehash(candidate))


class Phase06EvidenceReadinessCliTests(unittest.TestCase):
    def run_cli(self, payload, path="/dev/stdin"):
        return subprocess.run(
            [sys.executable,"-m","experiments.phase06_review.evidence_readiness",path],
            input=payload, text=True, capture_output=True, check=False,
            cwd=Path(__file__).resolve().parents[1],
        )

    @unittest.skipUnless(Path("/dev/stdin").exists(), "stdin file path unavailable")
    def test_cli_valid_fixture_exits_blocked(self):
        call = self.run_cli(json.dumps(build_packet(HISTORY)))
        self.assertEqual(call.returncode, 3, call.stderr)
        self.assertEqual(json.loads(call.stdout)["status"],"BLOCKED_MISSING_EVIDENCE")
        self.assertEqual(call.stderr,"")

    @unittest.skipUnless(Path("/dev/stdin").exists(), "stdin file path unavailable")
    def test_cli_invalid_input_is_rejected_without_report(self):
        for payload in ('{"scope":1,"scope":2}', "x"*8193):
            with self.subTest(length=len(payload)):
                call = self.run_cli(payload)
                self.assertEqual(call.returncode, 2)
                self.assertIn("INVALID_RECEIPT_FILE",call.stderr)
                self.assertEqual(call.stdout,"")

    def test_cli_absent_receipt_is_rejected_without_report(self):
        call = self.run_cli("",path="phase06-nonexistent-fixture-20420501.json")
        self.assertEqual(call.returncode, 2)
        self.assertIn("MISSING_RECEIPT",call.stderr)
        self.assertEqual(call.stdout,"")
