import copy
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from experiments.phase06_review import specialist_review_intake as intake

MODULE = "experiments.phase06_review.specialist_review_intake"
TODAY = date(2026,12,5)


class ReviewIntakeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.current = intake.build_manifest()

    def setUp(self):
        # Fictional complete-shape case; market and byte-match are not assertions
        # about the actual public references or the production pilot.
        self.synthetic = copy.deepcopy(self.current)
        self.synthetic["pilot_market"] = "ZZ"
        for src in self.synthetic["sources"].values():
            src["capture"] = "EXACT_CAPTURE_MATCH"
        self.packet = intake.blank(self.synthetic)
        self.packet["market"] = "ZZ"
        self.packet["specialist"] = self.metadata("specialist","a") | {
            "profile_sha256":self.synthetic["profile_sha256"],
            "checklist":self.synthetic["specialist_checklist"].copy(),
            "excluded_fields":self.synthetic["unsupported_fields"].copy()}
        for i,(k,v) in enumerate(self.synthetic["sources"].items()):
            self.packet["rights"][k] = self.metadata("rights-" + str(i),"b") | {
                "source_sha256":v["pinned_sha256"],"uses":self.synthetic["candidate_rights_uses"].copy(),
                "market":"ZZ"}

    def metadata(self, role, digit):
        return {"reviewer_ref":"review:"+role,"authority_ref":"review:authority-"+role,
                "signed_record_sha256":digit*64,"issued_on":"2026-12-01",
                "valid_until":"2026-12-06","revocation_reference":"review:revocation-record"}

    def check(self,packet=None,manifest=None):
        result = intake.evaluate(self.packet if packet is None else packet,
                                 self.synthetic if manifest is None else manifest,today=TODAY)
        for key,value in intake.HOLD.items():
            self.assertIs(result[key],value)
        self.assertTrue(result["independent_signature_and_authority_review_required"])
        return result

    def test_actual_packet_is_currently_blocked(self):
        self.assertEqual(len(self.current["fixture_receipt_sha256"]),6)
        r = self.check(intake.blank(self.current),self.current)
        self.assertIn("PILOT_MARKET_UNSET",r["blockers"])
        self.assertIn("SPECIALIST_REVIEW_MISSING",r["blockers"])
        self.assertIn("GB-ST1273:CAPTURE_DRIFT_REQUIRES_NEW_REVIEW",r["blockers"])
        self.assertTrue(all(s+":RIGHTS_REVIEW_MISSING" in r["blockers"]
                            for s in self.current["sources"]))

    def test_complete_synthetic_shape_never_authorizes_release(self):
        self.assertEqual(self.check()["status"],"STRUCTURE_READY_FOR_INDEPENDENT_VERIFICATION_ONLY")

    def test_other_manifest_cannot_inherit_review(self):
        self.packet["manifest_sha256"] = "c"*64
        self.assertIn("WRONG_MANIFEST",self.check()["blockers"])

    def test_other_specialist_profile_cannot_inherit_review(self):
        self.packet["specialist"]["profile_sha256"] = "c"*64
        self.assertIn("SPECIALIST_PROFILE_MISMATCH",self.check()["blockers"])

    def test_expired_boundary_is_exclusive_and_future_is_denied(self):
        for issued, valid in (("2026-12-01","2026-12-05"),("2026-12-06","2026-12-07")):
            with self.subTest(issued=issued,valid=valid):
                self.packet["rights"]["AU-SHBHCUT007"].update(issued_on=issued,valid_until=valid)
                self.assertIn("AU-SHBHCUT007:OUTSIDE_VALIDITY_WINDOW",self.check()["blockers"])

    def test_missing_revocation_reference_is_denied(self):
        self.packet["specialist"]["revocation_reference"] = None
        self.assertIn("SPECIALIST_REVOCATION_REFERENCE_MISSING",self.check()["blockers"])

    def test_different_market_and_source_digest_are_denied(self):
        self.packet["rights"]["AU-SHBHCUT007"].update(market="YY",source_sha256="c"*64)
        r=self.check()
        self.assertIn("AU-SHBHCUT007:MARKET_MISMATCH",r["blockers"])
        self.assertIn("AU-SHBHCUT007:SOURCE_DIGEST_MISMATCH",r["blockers"])

    def test_reviewer_roles_cannot_use_one_reviewer_or_one_evidence_record(self):
        r=self.packet["rights"]["AU-SHBHCUT007"]
        for field in ("reviewer_ref","signed_record_sha256"):
            with self.subTest(field=field):
                original=r[field]
                r[field]=self.packet["specialist"][field]
                self.assertIn("AU-SHBHCUT007:REVIEWER_OR_EVIDENCE_NOT_SEPARATE",
                              self.check()["blockers"])
                r[field]=original

    def test_unsupported_fields_and_rights_uses_cannot_be_omitted(self):
        self.packet["specialist"]["excluded_fields"].pop()
        self.packet["rights"]["AU-SHBHCUT007"]["uses"].pop()
        b=self.check()["blockers"]
        self.assertIn("UNSUPPORTED_FIELDS_NOT_EXCLUDED",b)
        self.assertIn("AU-SHBHCUT007:RIGHTS_SCOPE_INCOMPLETE",b)

    def test_drift_is_not_waived_by_a_complete_review_record(self):
        self.synthetic["sources"]["GB-ST1273"]["capture"]="SNAPSHOT_DIGEST_MISMATCH"
        self.assertIn("GB-ST1273:CAPTURE_DRIFT_REQUIRES_NEW_REVIEW",self.check()["blockers"])

    def test_self_declared_authority_wrong_shape_and_unknown_source_are_rejected(self):
        self.packet["specialist"]["authority_ref"]=self.packet["specialist"]["reviewer_ref"]
        self.packet["rights"]["ZZ-NEW"]=None
        b=self.check()["blockers"]
        self.assertIn("SPECIALIST_SELF_ATTESTED_SCOPE",b)
        self.assertIn("UNKNOWN_SOURCE",b)
        self.assertEqual(self.check(self.packet|{"customer_release_authorized":True})["blockers"],
                         ["INTAKE_SHAPE_REJECTED"])

    def test_cli_blocked_packet_and_duplicate_input_are_distinct(self):
        with TemporaryDirectory() as folder:
            p=Path(folder)/"fixture.json"
            runner=[sys.executable,"-m",MODULE,"--check",str(p)]
            p.write_text(json.dumps(intake.blank(self.current)))
            review=subprocess.run(runner,capture_output=True,text=True,timeout=5)
            self.assertEqual(review.returncode,3,review.stderr)
            self.assertEqual(json.loads(review.stdout)["status"],"BLOCKED_INCOMPLETE_REVIEW_PACKET")
            p.write_text('{"schema":"x","schema":"y"}')
            rejected=subprocess.run(runner,capture_output=True,text=True,timeout=5)
            self.assertEqual((rejected.returncode,rejected.stdout),(2,""))
