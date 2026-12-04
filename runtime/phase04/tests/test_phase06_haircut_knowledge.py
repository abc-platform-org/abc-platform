"""Provenance is not permission; exercise the complete synthetic pilot boundary."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from experiments.phase05_profiles.planner import load_profiles, plan
from experiments.phase05_profiles.review_packet import ARCHETYPE, build_packet
from experiments.phase06_review import haircut_knowledge as knowledge
from experiments.phase06_review.evidence_readiness import evaluate


BASE = Path(__file__).resolve().parents[1]
DEMO = [["scalp_concern", "NOT_REPORTED"], ["observation_review_state", "RECORDED"],
        ["style_budget", "QUICK"], ["transition", "VISIBLE"]]


class HaircutKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.report = evaluate(build_packet(DEMO))

    def test_candidate_metadata_cannot_clear_a_release_gate(self):
        k = knowledge.audit(self.report)
        self.assertEqual(len(k["sources"]), 2)
        self.assertEqual(len(k["claims"]), 2)
        self.assertEqual(k["status"], "BLOCKED_NO_APPROVED_KNOWLEDGE")
        self.assertTrue(all(not c["validates_pilot_field_choices"] for c in k["claims"]))
        self.assertTrue(all(s["capture_check"] == "SNAPSHOT_NOT_SUPPLIED"
                            and s["reuse_status"] == "REFERENCE_ONLY"
                            and not s["approved_for_product"] for s in k["sources"].values()))
        self.assertEqual({f["field"]: f["applicable"] for f in k["unsupported_pilot_fields"]},
                         {"transition": True, "edge_preference": False})
        self.assertIn("APPROVED_KNOWLEDGE_SOURCE",
                      [m["code"] for m in self.report["missing_evidence"]])

    def test_every_completed_phase05_haircut_path_stays_blocked(self):
        registry = load_profiles()
        profile = registry[2][ARCHETYPE]
        pending = [([], [])]
        completed = stopped = 0
        while pending:
            history, answers = pending.pop()
            result = plan(ARCHETYPE, answers, registry=registry)
            if result["status"] == "NEEDS_QUESTION":
                field = result["next_question"]
                for value in profile[field]["allowed_values"]:
                    pending.append((history + [[field, value]], answers + [
                        {"archetype": ARCHETYPE, "field": field, "value": value,
                         "source": profile[field]["source"]}]))
            elif result["status"] == "REVIEW_INPUTS_COMPLETE":
                report = evaluate(build_packet(history))
                self.assertEqual(knowledge.audit(report)["status"], "BLOCKED_NO_APPROVED_KNOWLEDGE")
                self.assertFalse(report["production_release_allowed"])
                self.assertIsNone(report["recommended_action"])
                completed += 1
            else:
                with self.assertRaises(ValueError):
                    build_packet(history)
                stopped += 1
        self.assertEqual(completed, 6)
        self.assertGreater(stopped, 0)

    def test_safety_unknown_reported_or_missing_cannot_generate_receipt(self):
        for history in ([], DEMO[1:], [["scalp_concern", "UNKNOWN"]],
                        [["scalp_concern", "REPORTED"]], DEMO[:1]):
            with self.subTest(history=history), self.assertRaises(ValueError):
                build_packet(history)

    def test_catalog_scope_edition_and_rights_edits_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "catalog.json"
            with patch.object(knowledge, "CATALOG", candidate):
                with self.assertRaisesRegex(knowledge.CatalogError, "CATALOG_UNAVAILABLE"):
                    knowledge.audit(self.report)
                original = json.loads(BASE.joinpath(
                    "experiments/phase06_review/haircut_knowledge.json").read_bytes())
                for key, value in (("scope", "OTHER"), ("catalog_version", "other"),
                                   ("sources", {"approved_for_product": True})):
                    candidate.write_text(json.dumps({**original, key: value}))
                    with self.subTest(key=key), self.assertRaisesRegex(
                        knowledge.CatalogError, "CATALOG_DIGEST_MISMATCH"
                    ):
                        knowledge.audit(self.report)

    def test_wrong_profile_or_field_does_not_inherit_candidates(self):
        for key in ("profile_file_sha256", "service", "checked_inputs"):
            report = deepcopy(self.report)
            report[key] = [] if key == "checked_inputs" else "OTHER"
            with self.subTest(key=key), self.assertRaisesRegex(knowledge.CatalogError, "BINDING_MISMATCH"):
                knowledge.audit(report)

    def test_snapshot_bounds_missing_drift_and_exact_match(self):
        fixture = b"fictional bytes"
        source = {"filename": "source.data", "sha256": sha256(fixture).hexdigest()}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            local = folder / source["filename"]
            for payload, expected in ((None, "SNAPSHOT_MISSING"),
                                      (fixture + b"\n", "SNAPSHOT_DIGEST_MISMATCH"),
                                      (b"a" * (knowledge.SOURCE_MAX + 1), "SNAPSHOT_OVERSIZED"),
                                      (fixture, "EXACT_CAPTURE_MATCH")):
                if payload is not None:
                    local.write_bytes(payload)
                self.assertEqual(knowledge._snapshot_status(folder, source), expected)
            local.unlink()
            local.mkdir()
            self.assertEqual(knowledge._snapshot_status(folder, source), "SNAPSHOT_UNREADABLE")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "experiments.phase06_review.evidence_readiness",
                               *args], cwd=BASE, capture_output=True, text=True, check=False)

    def test_cli_replays_demo_and_external_receipt_with_same_output(self):
        demo = self.cli("--demo", "--knowledge")
        self.assertEqual(demo.returncode, 3, demo.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            packet = Path(tmp) / "packet.json"
            packet.write_text(json.dumps(build_packet(DEMO)))
            external = self.cli(str(packet), "--knowledge")
            self.assertEqual(external.returncode, 3, external.stderr)
            self.assertEqual(demo.stdout, external.stdout)
            self.assertEqual(self.cli(str(packet), "--demo").returncode, 2)
        report = json.loads(demo.stdout)
        self.assertFalse(report["production_release_allowed"])
        self.assertIsNone(report["recommended_action"])

    def test_cli_mutated_snapshot_is_diagnostic_and_never_permission(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "st1273.html").write_bytes(b"not the referenced source")
            result = self.cli("--demo", "--snapshots", tmp)
        self.assertEqual(result.returncode, 3, result.stderr)
        report = json.loads(result.stdout)
        sources = report["knowledge_candidates"]["sources"]
        self.assertEqual(sources["GB-ST1273"]["capture_check"], "SNAPSHOT_DIGEST_MISMATCH")
        self.assertEqual(sources["AU-SHBHCUT007"]["capture_check"], "SNAPSHOT_MISSING")
        self.assertIsNone(report["recommended_action"])
        self.assertFalse(report["production_release_allowed"])
