"""Offline Tehran rehearsal; no venue, credential, signature or customer is real."""

from copy import deepcopy
from datetime import date
from pathlib import Path
import unittest

from experiments.phase05_profiles.review_packet import build_packet
from experiments.phase06_review import evidence_readiness, haircut_knowledge
from experiments.phase06_review import specialist_review_intake as intake

TODAY = date(2026, 12, 5)
TEHRAN = "IR-THR"
FIXTURE_VENUE = "synthetic:tehran-venue-01"
CONSULTATION = [
    ["scalp_concern", "NOT_REPORTED"],
    ["observation_review_state", "RECORDED"],
    ["style_budget", "QUICK"],
    ["transition", "VISIBLE"],
]
DECISION = Path(__file__).resolve().parents[3] / "governance/abc_phase06_iran_pilot_decision.v1.review.json"


def mock_metadata(role, digit):
    return {
        "reviewer_ref": "review:synthetic-" + role,
        "authority_ref": "review:synthetic-test-authority-" + role,
        "signed_record_sha256": digit * 64,  # Placeholder, not a signature.
        "issued_on": "2026-12-04",
        "valid_until": "2026-12-06",
        "revocation_reference": "review:synthetic-test-revocation-" + role,
    }


class TehranDryRun(unittest.TestCase):
    def setUp(self):
        self.canonical = intake.build_manifest()
        self.locality = intake.read_bounded(DECISION)
        self.mock = deepcopy(self.canonical)
        # Test-only branch of the intake, deliberately distinct from the
        # canonical manifest. The observed source drift stays in the original.
        self.mock.pop("manifest_sha256")
        self.mock["pilot_market"] = TEHRAN
        for source in self.mock["sources"].values():
            source["capture"] = "EXACT_CAPTURE_MATCH"
            source["observed_sha256"] = source["pinned_sha256"]
        self.mock["manifest_sha256"] = intake.sha256(intake.canonical(self.mock))
        self.packet = intake.blank(self.mock)
        self.packet["market"] = TEHRAN
        self.packet["specialist"] = mock_metadata("specialist", "a") | {
            "profile_sha256": self.mock["profile_sha256"],
            "checklist": self.mock["specialist_checklist"],
            "excluded_fields": self.mock["unsupported_fields"],
        }
        for i, (name, src) in enumerate(self.mock["sources"].items(), 11):
            self.packet["rights"][name] = mock_metadata("rights-" + name, format(i, "x")) | {
                "source_sha256": src["pinned_sha256"],
                "uses": self.mock["candidate_rights_uses"],
                "market": TEHRAN,
            }

    def evaluate(self, packet, manifest):
        result = intake.evaluate(packet, manifest, today=TODAY)
        for key, value in intake.HOLD.items():
            self.assertIs(result[key], value)
        self.assertIs(result["independent_signature_and_authority_review_required"], True)
        return result

    def test_fictional_venue_does_not_fill_live_venue_or_permissions(self):
        self.assertEqual(FIXTURE_VENUE, "synthetic:tehran-venue-01")
        market = self.locality["market"]
        self.assertEqual((market["country_code"], market["province"], market["city"]),
                         ("IR", "Tehran", "Tehran"))
        self.assertIsNone(market["venue_ref"])
        self.assertIsNone(market["venue_license_ref"])
        self.assertIn("PILOT_VENUE_UNSET", self.locality["outstanding"])
        for key in ("customer_data_allowed", "eng05_ingestion_authorized",
                    "eng06_dispatch_authorized", "customer_release_authorized"):
            self.assertIs(self.locality[key], False)
        for key in ("manifest_sha256", "profile_sha256", "catalog_sha256"):
            alias = "review_manifest_sha256" if key == "manifest_sha256" else key
            self.assertEqual(self.locality["baseline"][alias], self.canonical[key])

    def test_fictional_consultation_replays_without_recommendation(self):
        packet = build_packet(CONSULTATION)
        report = evidence_readiness.evaluate(packet)
        self.assertIn(packet["receipt_sha256"], self.canonical["fixture_receipt_sha256"])
        self.assertEqual(report["status"], "BLOCKED_MISSING_EVIDENCE")
        self.assertEqual(haircut_knowledge.audit(report)["status"], "BLOCKED_NO_APPROVED_KNOWLEDGE")
        self.assertIsNone(report["recommended_action"])
        self.assertIs(report["production_release_allowed"], False)

    def test_fictional_concern_and_unknown_stop_before_receipt(self):
        for value in ("REPORTED", "UNKNOWN"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_packet([["scalp_concern", value], *CONSULTATION[1:]])

    def test_complete_fictional_reviews_pass_shape_only(self):
        report = self.evaluate(self.packet, self.mock)
        self.assertEqual(report["status"], "STRUCTURE_READY_FOR_INDEPENDENT_VERIFICATION_ONLY")
        self.assertEqual(report["blockers"], [])

    def test_fictional_reviews_cannot_be_reused_on_canonical_manifest(self):
        report = self.evaluate(self.packet, self.canonical)
        self.assertIn("WRONG_MANIFEST", report["blockers"])
        self.assertIn("GB-ST1273:CAPTURE_DRIFT_REQUIRES_NEW_REVIEW", report["blockers"])

    def test_wrong_market_expired_review_and_nonindependent_roles_fail(self):
        self.packet["market"] = "IR-ESF"
        self.packet["specialist"]["valid_until"] = TODAY.isoformat()
        self.packet["rights"]["AU-SHBHCUT007"]["reviewer_ref"] = self.packet["specialist"]["reviewer_ref"]
        blockers = self.evaluate(self.packet, self.mock)["blockers"]
        for error in ("MARKET_MISMATCH", "SPECIALIST_OUTSIDE_VALIDITY_WINDOW",
                      "AU-SHBHCUT007:REVIEWER_OR_EVIDENCE_NOT_SEPARATE"):
            self.assertIn(error, blockers)
