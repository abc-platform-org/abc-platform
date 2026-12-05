import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments.phase05_profiles.build_pilot_preview import build_graph
from experiments.phase06_review import offline_decision_trace as trace

MODULE = "experiments.phase06_review.offline_decision_trace"


class DecisionTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = [node["review_receipt"] for node in build_graph()["nodes"].values()
                        if "review_receipt" in node]

    def test_all_six_completed_fixtures_replay_and_abstain(self):
        results = [trace.replay(p) for p in self.fixtures]
        self.assertEqual(len({r["trace_sha256"] for r in results}), 6)
        for packet, r in zip(self.fixtures, results):
            self.assertEqual(r, trace.replay(packet))
            self.assertEqual(r["receipt_sha256"], packet["receipt_sha256"])
            self.assertEqual([s["engine"] for s in r["stages"]],
                             ["ENG-03", "ENG-04", "ENG-05", "ENG-06", "ENG-07"])
            self.assertEqual(r["stages"][-2]["state"], "ABSTAINED_MISSING_EVIDENCE")
            self.assertEqual(r["stages"][-1]["state"], "NOT_DISPATCHED")
            self.assertIsNone(r["recommendation"])
            self.assertIsNone(r["look_spec"])
            self.assertIs(r["downstream_dispatch_authorized"], False)
            self.assertIs(r["customer_release_authorized"], False)
            self.assertEqual(r["trace_sha256"],
                             trace.digest({k: v for k, v in r.items() if k != "trace_sha256"}))

    def test_mutated_or_self_attested_receipts_are_rejected(self):
        for field, value in (("human_review_attested", True),
                             ("scope", "PRODUCTION"), ("profile_version", "other")):
            with self.subTest(field=field), self.assertRaises(trace.evidence.RejectedEvidence):
                trace.replay(self.fixtures[0] | {field: value})

    def test_reference_manifest_drift_fails_closed(self):
        original = trace.intake.read_bounded(trace.MANIFEST)
        with patch.object(trace.intake, "read_bounded", return_value=original | {"pilot_market": "IR"}):
            with self.assertRaisesRegex(ValueError, "REVIEW_MANIFEST_DRIFT"):
                trace.replay(self.fixtures[0])

    def test_consistent_manifest_without_pinned_receipt_is_rejected(self):
        manifest = trace.intake.read_bounded(trace.MANIFEST)
        manifest["fixture_receipt_sha256"].remove(self.fixtures[0]["receipt_sha256"])
        manifest.pop("manifest_sha256")
        manifest["manifest_sha256"] = trace.digest(manifest)
        with (patch.object(trace.intake, "build_manifest", return_value=manifest),
              patch.object(trace.intake, "read_bounded", return_value=manifest)):
            with self.assertRaisesRegex(ValueError, "RECEIPT_NOT_PINNED"):
                trace.replay(self.fixtures[0])

    def test_candidate_source_cannot_represent_approval(self):
        candidate = copy.deepcopy(trace.knowledge.audit(trace.evidence.evaluate(self.fixtures[0])))
        next(iter(candidate["sources"].values()))["approved_for_product"] = True
        with patch.object(trace.knowledge, "audit", return_value=candidate):
            with self.assertRaisesRegex(ValueError, "UNEXPECTED_AUTHORITY_STATE"):
                trace.replay(self.fixtures[0])

    def test_cli_fixture_and_rejected_input_have_distinct_exit(self):
        command = [sys.executable, "-m", MODULE]
        run = subprocess.run(command + ["--fixture"], capture_output=True, check=False)
        repeat = subprocess.run(command + ["--fixture"], capture_output=True, check=False)
        self.assertEqual(run.returncode, 3, run.stderr)
        self.assertEqual(run.stdout, repeat.stdout)
        self.assertEqual(len(json.loads(run.stdout)), 6)
        with TemporaryDirectory() as td:
            receipt = Path(td) / "receipt.json"
            receipt.write_text('{"scope":"X","scope":"Y"}', encoding="utf-8")
            bad = subprocess.run(command + ["--receipt", str(receipt)], capture_output=True, check=False)
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(bad.stdout, b"")


if __name__ == "__main__":
    unittest.main()
