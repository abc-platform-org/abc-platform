import copy
import importlib.util
import json
from pathlib import Path
import unittest

from experiments.phase10_salon.rehearse_phase10 import rehearse

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("phase10_exit", ROOT / "scripts" / "validate_phase10_exit_review.py")
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


class TestPhase10ExitReview(unittest.TestCase):
    def setUp(self):
        self.packet = json.loads((ROOT / "governance/abc_phase10_exit_review.v1.json").read_text())

    def test_rehearsal_matches_saved_receipt_chain_and_no_delivery(self):
        evidence = json.loads((ROOT / self.packet["synthetic_artifact"]).read_text())
        self.assertEqual(rehearse(), evidence)
        before, after = evidence["before_reversal"], evidence["after_opt_out_and_reversal"]
        self.assertEqual(before["appointment_window"]["value"], 1)
        self.assertEqual(before["fixture_journal_net"]["amount_minor"], 22000)
        self.assertEqual(after["fixture_journal_net"]["amount_minor"], 0)
        self.assertNotIn("REBOOK_REVIEW", {item["kind"] for item in after["notices"]})
        self.assertFalse(evidence["external_effect"])
        self.assertEqual(evidence["other_tenant_notices"], [])

    def test_missing_duplicate_or_unearned_acceptance_is_rejected(self):
        for defect in ("missing", "duplicate", "accepted", "hold_removed"):
            packet = copy.deepcopy(self.packet)
            rows = packet["acceptance_rows"]
            if defect == "missing":
                rows.pop()
            elif defect == "duplicate":
                rows[-1] = rows[0]
            elif defect == "accepted":
                rows[0]["acceptance"] = "PASS"
            else:
                packet["phase_10"] = "PASS"
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                GATE.validate(ROOT, packet)
        self.assertEqual(GATE.validate(ROOT, self.packet)["tracked"], 18)
