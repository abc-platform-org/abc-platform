"""Regression checks for the review-only source inventory."""
import unittest
from unittest.mock import patch

from build_phase04_ownership_audit import BASE, build, git


class OwnershipAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inventory = build(BASE)

    def test_counts_and_immutability(self):
        row = self.inventory
        self.assertEqual(row["source_commit"], BASE)
        self.assertEqual(row["source_tree"], "0c48e40b41c7c88e7528efa4c5b768c995fd27de")
        self.assertEqual([len(row[key]) for key in ("engines", "workflow_handoffs",
                        "runtime_files", "static_migrations", "http_inventory", "design_events")],
                         [19, 16, 76, 34, 41, 25])
        self.assertEqual(sum(len(e["gates"]) for e in row["engines"]), 190)
        self.assertEqual(row, build(BASE))

    def test_legacy_transport_does_not_assign_eng19(self):
        row = self.inventory
        self.assertEqual(len(row["unresolved_legacy_transport"]), 3)
        self.assertIsNone(row["engines"][18]["implementation_module"])
        for module in row["runtime_files"]:
            if module["path"].split("/")[-1].startswith("eng19_review_"):
                self.assertFalse(module["canonical_registry_bindings"])

    def test_scope_is_not_upgraded(self):
        row = self.inventory
        self.assertFalse(row["canonical_dispatch_authorized"])
        self.assertFalse(row["release_authorized"])
        self.assertTrue(all(not edge["canonical_dispatch_proven"] for edge in row["workflow_handoffs"]))
        self.assertTrue(all(not edge["runtime_enabled"] for edge in row["v2_adapter_quarantine"]))
        self.assertEqual(sum(edge["test_source"] is not None for edge in row["workflow_handoffs"]), 5)
        self.assertEqual(row["workflow_handoffs"][4]["bounded_evidence_scope"], "CONTRACT_PREFLIGHT_ONLY")

    def test_drifts_fail_closed(self):
        changes = [
            ("abc_v2_to_19_adapters.v0.review.json", b'"runtime_enabled": false', b'"runtime_enabled": true', "quarantine"),
            ("abc_workflow_19.v0.review.json", b"SPEC_ONLY_UNWIRED", b"OPERATIONAL", "edge boundary"),
            ("API_IMPLEMENTATION_MATRIX.csv", b"getConsultation", b"missingOperation", "API implementation"),
        ]
        for suffix, old, new, error in changes:
            with self.subTest(suffix=suffix):
                def mutated(*args):
                    data = git(*args)
                    if args[0] == "show" and args[1].endswith(suffix):
                        if old not in data:
                            raise AssertionError("mutation did not match")
                        return data.replace(old, new, 1)
                    return data
                with patch("build_phase04_ownership_audit.git", side_effect=mutated):
                    with self.assertRaisesRegex(ValueError, error):
                        build(BASE)


if __name__ == "__main__":
    unittest.main()
