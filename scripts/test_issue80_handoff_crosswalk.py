"""Regression tests for the evidence crosswalk; not a runtime authorizer."""
import json
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

import build_issue80_handoff_crosswalk as crosswalk

ROOT = Path(__file__).resolve().parents[1]


class CrosswalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = crosswalk.build()

    def test_exact_tree_and_reproducible_document(self):
        recorded = json.loads((ROOT/"governance"/crosswalk.F).read_text())
        self.assertEqual(recorded,self.report)
        self.assertEqual(recorded["source_commit"],crosswalk.BASE)
        self.assertEqual(recorded["source_tree"],crosswalk.git("rev-parse",crosswalk.BASE+"^{tree}").decode().strip())

    def test_historical_approval_does_not_roll_forward(self):
        self.assertEqual(self.report["prior_review"]["scope"],"MAPPING_AND_REVIEW_CONTRACT_ONLY")
        self.assertFalse(self.report["prior_review"]["applies_to_this_sha"])
        self.assertTrue(all(v is None for v in self.report["current_review"].values()))

    def test_roles_and_legacy_transport_are_not_interchangeable(self):
        r=self.report
        self.assertEqual([r["owners"][e]["logical_owner_key"] for e in
                         ("ENG-04","ENG-05","ENG-06","ENG-15","ENG-19")],
                         ["BEAUTY_ANALYSIS","KNOWLEDGE_ONTOLOGY","DECISION_RECOMMENDATION",
                          "TECHNICAL_PLANNING","OPPORTUNITY_AUTOMATION"])
        self.assertTrue(all(x["canonical_owner"] is None for x in r["legacy_transport"]))
        self.assertFalse(r["technical_plan_adapter"]["implicit_routing"])
        self.assertFalse(r["technical_plan_adapter"]["mapping"]["runtime_enabled"])

    def test_guards_preserve_stops(self):
        r=self.report
        gates={e["to"]:[g["gate_id"] for g in e["policy_prerequisites"]] for e in r["edges"]}
        self.assertEqual(gates["ENG-06"],["GATE_P2_DECISION"])
        self.assertEqual(gates["ENG-15"],["GATE_P3_SELECTED_LOOK_LOCK","GATE_P4_TECHNICAL_SOP"])
        self.assertTrue(all(x["runtime_dispatch_authorized"] is False for x in r["edges"]))
        self.assertIs(r["runtime_dispatch_authorized"],False)
        self.assertIs(r["professional_plan_authorized"],False)
        self.assertIs(r["customer_release_approved"],False)
        self.assertEqual(r["operational_disposition_by_state"]["BLOCKED_PROFESSIONAL_SOURCE"],
                         "INTERNAL_EVIDENCE_ONLY")
        self.assertEqual(r["operational_disposition_by_state"]["UNKNOWN_VERSION"],"REJECT")

    def under_review_edit(self,path,edit,error):
        git=crosswalk.git
        def changed(*args):
            data=git(*args)
            if args==("show",f"{crosswalk.BASE}:{path}"):
                obj=json.loads(data)
                edit(obj)
                return json.dumps(obj).encode()
            return data
        with patch.object(crosswalk,"git",side_effect=changed),self.assertRaisesRegex(ValueError,error):
            crosswalk.build()


    def test_all_current_modules_receive_explicit_review_disposition(self):
        r=self.report
        added=r["inventory"]["added_runtime_dispositions"]
        retained=r["inventory"]["retained_runtime_dispositions"]
        self.assertEqual((len(added),len(retained)),(14,76))
        self.assertEqual(len({x["path"] for x in added+retained}),90)
        self.assertEqual(len(r["owners"]),19)
        self.assertEqual(sum(x["bytes_changed"] for x in retained),6)
        for row in added:
            self.assertIsNone(row["approved_canonical_owner"])
            self.assertEqual(row["review_status"],"OPEN")
            self.assertFalse(row["runtime_dispatch_authorized"])
            self.assertEqual(row["sha256"],crosswalk.digest(crosswalk.git("show",f"{crosswalk.BASE}:{row['path']}")))
            self.assertGreaterEqual(len(row["evidence_refs"]),1)
            for ref in row["evidence_refs"]:
                self.assertEqual(ref["sha256"],crosswalk.digest(crosswalk.git("show",f"{crosswalk.BASE}:{ref['path']}")))
        for row in retained:
            self.assertEqual(row["review_status"],"OPEN")
            self.assertFalse(row["runtime_dispatch_authorized"])

    def test_unknown_added_module_cannot_be_silently_adjudicated(self):
        inventory=crosswalk.build_inventory(crosswalk.BASE)
        inventory["runtime_files"].append({"path":crosswalk.R+"surprise_unreviewed.py"})
        with patch.object(crosswalk,"build_inventory",return_value=inventory),self.assertRaisesRegex(ValueError,"delta must be adjudicated"):
            crosswalk.build()

    def test_removed_runtime_module_cannot_be_silently_adjudicated(self):
        inventory=crosswalk.build_inventory(crosswalk.BASE)
        inventory["runtime_files"].pop(0)
        with patch.object(crosswalk,"build_inventory",return_value=inventory),self.assertRaisesRegex(ValueError,"delta must be adjudicated"):
            crosswalk.build()

    def test_check_rejects_changed_reviewed_source_on_candidate_head(self):
        original=crosswalk.git
        def changed(*args):
            if args and args[0]=="diff":
                return (crosswalk.R+"new_unreviewed_runtime.py\n").encode()
            return original(*args)
        with patch.object(crosswalk,"git",side_effect=changed), patch.object(sys,"argv",["crosswalk","--check"]), self.assertRaisesRegex(ValueError,"reviewed source changed"):
            crosswalk.main()

    def test_duplicate_canonical_id_is_denied_even_if_last_row_is_valid(self):
        self.under_review_edit(crosswalk.REGISTRY,lambda r:r["engines"].append(dict(r["engines"][0])),"duplicate canonical ID")

    def test_duplicate_handoff_is_denied_even_if_last_row_is_valid(self):
        self.under_review_edit(crosswalk.WORKFLOW,lambda r:r["handoffs"].append(dict(r["handoffs"][0])),"duplicate handoff")

    def test_duplicate_policy_gate_is_denied_even_if_last_row_is_valid(self):
        self.under_review_edit(crosswalk.WORKFLOW,lambda r:r["required_policy_gates"].append(dict(r["required_policy_gates"][0])),"duplicate policy gate")

    def test_authorizing_schema_drift_is_denied(self):
        self.under_review_edit(crosswalk.SCHEMA,
            lambda s:s["properties"]["execution_authorized"].update(const=True),"schema authority drift")

    def test_changing_one_edge_owner_is_denied(self):
        def edit(w):
            next(r for r in w["handoffs"] if (r["from"],r["to"])==("ENG-05","ENG-06"))["artifact"]="AUDITABLE_RECOMMENDATION_DECISION"
        self.under_review_edit(crosswalk.WORKFLOW,edit,"canonical edge ownership")

    def test_operational_adapter_is_denied(self):
        self.under_review_edit(crosswalk.ADAPTERS,
            lambda a:a["adapters"][0].update(runtime_enabled=True),"must remain quarantined")

    def test_invented_automation_transport_owner_is_denied(self):
        def edit(l):
            next(v for v in l["entries"] if v["historical_role"]=="REVIEW_TRANSPORT")["canonical_owner"]="ENG-19"
        self.under_review_edit(crosswalk.LEGACY,edit,"cannot own automation")
