import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import build_phase04_ownership_gate_packet as packet


class OwnershipGatePacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = packet.build()

    def test_all_tables_covered_without_ratification(self):
        rows = self.result["tables"]
        self.assertEqual(len(rows), 57)
        new = [r for r in rows if r["status"] == "PROPOSED_ON_SOURCE_AND_LAB_EVIDENCE"]
        self.assertEqual(len(new), 41)
        self.assertTrue(all(r["candidate_responsibility"] and r["evidence"] for r in new))
        self.assertTrue(all(not r["formal_owner_approval"] for r in rows))
        legacy35 = next(r for r in rows if r["table"] == "eng04_06_jobs")
        self.assertEqual(legacy35["associated_engines"], ["ENG-04", "ENG-05", "ENG-06"])

    def test_all_scoped_gates_open_with_reviewer(self):
        rows = self.result["a2_gate_rows"]
        self.assertEqual(len({(r["scope"],r["gate"]) for r in rows}),80)
        self.assertEqual(sum(len(r["fresh_bounded_cases"]) for r in rows),10)
        self.assertTrue(all(r["status"] == "OPEN" and r["reviewer_acceptance"] is None and r["expected_reviewer"]
                            for r in rows))

    def test_canonical_acceptance_blocked(self):
        self.assertEqual(self.result["issue82"]["status"], "BLOCKED_AT_CANONICAL_PREFLIGHT_NOT_RUN")
        self.assertEqual(len(self.result["issue82"]["unverified_canonical_edges"]), 4)
        self.assertFalse(self.result["release_approved"])

    def test_lost_catalog_row_rejected(self):
        original = packet.worktree_doc
        def altered(path):
            data = copy.deepcopy(original(path))
            data["tables"].pop()
            return data
        with patch.object(packet, "worktree_doc", side_effect=altered), self.assertRaisesRegex(ValueError, "catalog scope"):
            packet.build()

    def test_no_pass_from_wrong_receipt_or_skip(self):
        original = packet.worktree_doc
        for field, value in (("tested_commit", "0"*40), ("skips", 1)):
            with self.subTest(field=field):
                def altered(path):
                    data = copy.deepcopy(original(path))
                    data[field] = value
                    return data
                with patch.object(packet, "worktree_doc", side_effect=altered), self.assertRaisesRegex(ValueError, "receipt"):
                    packet.build()

    def test_historical_gate_change_not_overwritten(self):
        original = packet.doc
        def altered(path):
            d = copy.deepcopy(original(path))
            if path == packet.HIST:
                d["scopes"][0]["gates"][0]["operational_status"] = "PASS"
            return d
        with patch.object(packet, "doc", side_effect=altered), self.assertRaisesRegex(ValueError, "changed gate disposition"):
            packet.build()

    def test_ledger_regeneration_is_deterministic(self):
        p = Path(packet.ROOT) / "governance/abc_phase04_ownership_gate_packet.v1.review.json"
        self.assertEqual(p.read_text(), json.dumps(self.result, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
