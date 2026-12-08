import copy
import unittest
from promotion_gate import NEGATIVES, REGIONS, REQUIRED, adjudicate

def fixture():
    zones=[dict(region=r,eligible=40,covered=34,locked=3,not_proposed=2,insufficient_tone=1,
                passed=True,coverage=.85) for r in REGIONS]
    return [dict(case=c,decision="WITHHOLD_NO_QUALIFIED_MASK") if c in NEGATIVES else
            dict(case=c,protected_host_replay=dict(status="REVIEW_ONLY",changed_locked=0,changed_outside=0,
                 regional=dict(status="SYNTHETIC_REGIONAL_CHECK_PASS",rows=copy.deepcopy(zones))))
            for c in REQUIRED]

class PromotionTest(unittest.TestCase):
    def test_success_is_synthetic_only(self):
        r=adjudicate(fixture())
        self.assertEqual(r["status"],"PASS_SYNTHETIC_ONLY")
        self.assertIs(r["customer_release_authorized"],False)
        self.assertIs(r["phase_07_accepted"],False)

    def test_missing_duplicate_and_extra_cases_fail_closed(self):
        f=fixture()
        for rows in (f[:-1],f+[f[0]],[f[0]]*len(f)):
            self.assertEqual(adjudicate(rows)["reason"],"CASE_MANIFEST_MISMATCH")

    def test_one_protection_failure_blocks_all(self):
        for counter in (None, False, "0", 1):
            f=fixture()
            f[7]["protected_host_replay"]["changed_locked"]=counter
            self.assertEqual(adjudicate(f)["failures"],[[REQUIRED[7],"PROTECTED_OR_OUTSIDE_NOT_ZERO"]])

    def test_one_wrong_region_blocks_all(self):
        for change in (dict(covered=33),dict(coverage=.95),dict(eligible=1),dict(locked=False),
                       dict(passed=1),dict(region="tips"),dict(coverage=float("nan"))):
            f=fixture()
            f[3]["protected_host_replay"]["regional"]["rows"][0].update(change)
            self.assertEqual(adjudicate(f)["failures"],[[REQUIRED[3],"REGIONAL_EVIDENCE_NOT_PASSING"]])

    def test_false_positive_and_missing_output(self):
        f=fixture()
        f[-1]["decision"]="REVIEW_ONLY"
        f[0].pop("protected_host_replay")
        self.assertEqual(adjudicate(f)["failures"],[[REQUIRED[0],"NO_PROTECTED_OUTPUT"],
                    [REQUIRED[-1],"NEGATIVE_NOT_REJECTED_AT_PROPOSAL"]])

if __name__=="__main__":
    unittest.main()
