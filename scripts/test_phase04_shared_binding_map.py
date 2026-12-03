import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import build_phase04_shared_binding_map as catalog


class SharedBindingMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = catalog.build()

    def test_covers_all_registered_surfaces(self):
        lengths = {"runtime_modules": 76, "events": 25, "public_api": 41, "workflow_edges": 16,
                   "disposable_pg_catalog": 57, "disposable_pg_roles": 13}
        self.assertEqual({x: len(self.report[x]) for x in lengths}, lengths)
        self.assertFalse(any(x["disposition"] == "UNRESOLVED_OWNERSHIP" for x in self.report["runtime_modules"]))
        self.assertEqual(sum(x["ownership_witness"] is not None for x in self.report["disposable_pg_catalog"]), 16)

    def test_event_rows_distinguish_declared_and_live_witness(self):
        events = {x["event_type"]: x for x in self.report["events"]}
        self.assertEqual({e for e,x in events.items() if "consumer" in x}, {"SESSION_CREATED", "ANSWER_RECORDED"})
        self.assertEqual(events["SESSION_CREATED"]["fixture_db_role"], "abc_worker")
        self.assertEqual(len(events["SESSION_CREATED"]["postgres_producer_sources"]), 3)
        self.assertEqual(events["ANSWER_RECORDED"]["fixture_db_role"], "abc_answer_worker")
        self.assertEqual(events["LOOK_SPEC_VERSIONED"]["disposition"], catalog.NO_WITNESS)

    def test_media_and_legacy_transport_are_not_released(self):
        scopes = {x["scope"] for x in self.report["other_http_surfaces"]}
        self.assertIn("DENY_ONLY_NO_MEDIA_INGEST", scopes)
        self.assertEqual(sum(bool(x["runtime_owner_evidence"]) for x in self.report["public_api"]), 2)
        self.assertTrue(all(x["release"] == "NOT_RELEASED" for x in self.report["public_api"]))
        legacy = [x for x in self.report["runtime_modules"] if x["shared_group"] == "legacy_review_transport"]
        self.assertTrue(legacy)
        self.assertTrue(all("ENG-19" not in x["canonical_registry_bindings"] for x in legacy))

    def test_unwired_edges_and_closed_release_are_preserved(self):
        edges = self.report["workflow_edges"]
        self.assertEqual(sum(x["bounded_witness"] is not None for x in edges), 5)
        self.assertTrue(all(not x["canonical_execution_verified"] for x in edges))
        self.assertEqual(edges[4]["bounded_witness"]["scope"], "PREFLIGHT_DENIAL_ONLY")
        self.assertFalse(self.report["release_approved"])

    def test_unknown_protocol_or_event_producer_is_rejected(self):
        original = catalog.document
        edits = [
            (catalog.WORKFLOW, lambda x: x["handoffs"][0].update(status="RELEASED")),
            (catalog.C + "events.json", lambda x: x["event_types"][0].update(producer_engine_id="ENG-02")),
            (catalog.G + "abc_v2_to_19_adapters.v0.review.json",
             lambda x: x["adapters"][0].update(runtime_enabled=True)),
        ]
        for path, change in edits:
            with self.subTest(path=path):
                def wrong(p):
                    row = copy.deepcopy(original(p))
                    if p == path:
                        change(row)
                    return row
                with patch.object(catalog, "document", side_effect=wrong), self.assertRaises(ValueError):
                    catalog.build()

    def test_unknown_evidence_case_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown case"):
            catalog.test_pointer("test_pg_outbox.py", "test_not_in_source")

    def test_checked_in_ledger_is_deterministic(self):
        path = Path(catalog.ROOT) / "governance/abc_phase04_shared_binding_map.v1.review.json"
        self.assertEqual(path.read_text(), json.dumps(self.report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
