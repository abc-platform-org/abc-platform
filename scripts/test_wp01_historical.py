"""Historical packet only: no runtime approval, no network, no migration."""
import copy
import json
from pathlib import Path
import sys
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime/phase04"))
from wp01_historical.eng05_external_evidence_reconciliation import verify_reconciliation
from abc_foundation.eng05_professional_sources import SourceGovernanceError


class HistoricalPacket(unittest.TestCase):
    def setUp(self):
        self.packet = json.loads(subprocess.check_output(["git","show","9fff1f1550d91c001a37999b7bc17e96fc95241b:governance/abc_eng05_trgs530_external_evidence_reconciliation.v1.review.json"],cwd=ROOT))

    def test_original_review_is_still_held(self):
        receipt = verify_reconciliation(self.packet)
        self.assertEqual(len(receipt["pending_approval_domains"]), 6)
        for key in ("professional_runtime_authorized", "eng05_to_eng06_dispatch_authorized", "customer_release_approved"):
            self.assertIs(receipt[key], False)

    def test_no_promotion_of_historical_receipt(self):
        for key in ("professional_runtime_authorized", "eng05_to_eng06_dispatch_authorized", "customer_release_approved", "external_messages_sent"):
            with self.subTest(key=key):
                packet=copy.deepcopy(self.packet)
                packet[key]=True
                with self.assertRaises(SourceGovernanceError):
                    verify_reconciliation(packet)

    def test_no_unsigned_rights_and_credentials(self):
        for group,key,val in (("legal_rights","rights_holder_explicit_permission_received",True),("professional_credential","verified_personnel_count",1),("primary_pdf","verified_raw_file_bytes",True)):
            with self.subTest(key=key):
                packet=copy.deepcopy(self.packet)
                packet[group][key]=val
                with self.assertRaises(SourceGovernanceError):
                    verify_reconciliation(packet)
