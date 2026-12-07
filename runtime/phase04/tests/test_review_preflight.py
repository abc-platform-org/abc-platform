"""Checks for the metadata-only, non-authorizing Phase 07 preflight."""
import copy
import json
import unittest
from pathlib import Path

from experiments.phase07_visual import review_preflight as review


def complete_claims():
    """Deliberately unverifiable references: exercise shape, not actual approval."""
    axes = dict(zip(review.AXES, ("LIGHT-A", "FRONT", "TONE-A", "TEXTURE-A", "CLEAR")))
    plan = {"p95_budget_ms": 100, "groups": [{"axes": axes, "minimum": 1}]}
    context = {
        "scope": "REPRESENTATIVE", "engine": "SERVICE_AWARE_CANDIDATE", "candidate_commit": "1" * 40,
        "artifact_sha": "2" * 64, "cohort_sha": "3" * 64, "protocol_sha": "4" * 64,
        "coverage_plan_sha": review.context_hash(plan), "device_code": "DEVICE-A",
    }
    proofs = {
        name: {"receipt_id": name.upper() + "-01", "receipt_sha": "5" * 64,
               "context_sha": review.context_hash(context)}
        for name in review.PROOFS
    }
    sample = {"sample_id": "SAMPLE-A", "axes": dict(axes), "outside_pixels": 0,
              "protected_pixels": 0, "latency_ms": 100, "ratings": dict.fromkeys(review.DIMENSIONS, "PASS")}
    observations = {"samples": [sample], "controls": dict(review.NEGATIVES)}
    for purpose in ("device", "specialist"):
        proofs[purpose]["observations_sha"] = review.context_hash(observations)
    return {"schema": review.SCHEMA, "context": context, "coverage_plan": plan, "proofs": proofs,
            **observations}


class ReviewPreflightTests(unittest.TestCase):
    def test_complete_claims_never_authorize_anything(self):
        result = review.inspect(complete_claims())
        self.assertEqual(result["status"], "STRUCTURE_MATCHED_INDEPENDENT_VERIFICATION_REQUIRED")
        self.assertEqual(result["p95_ms_nearest_rank"], 100)
        for field in ("independent_records_verified", "media_ingest_authorized",
                      "phase_07_accepted", "phase_08_entry_authorized", "customer_release_authorized"):
            self.assertIs(result[field], False)

    def test_synthetic_project_packet_stays_held(self):
        path = Path(review.__file__).with_name("review_preflight.synthetic.v1.json")
        result = review.inspect(json.loads(path.read_bytes()))
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("FIXTURE_EVIDENCE_ONLY", result["blockers"])
        self.assertIn("MISSING_SPECIALIST", result["blockers"])
        self.assertIs(result["media_ingest_authorized"], False)

    def test_forged_plan_or_stale_receipts_are_detected(self):
        packet = complete_claims()
        packet["coverage_plan"]["p95_budget_ms"] = 900
        with self.assertRaisesRegex(review.InvalidPacket, "COVERAGE_PLAN_DIGEST_MISMATCH"):
            review.inspect(packet)
        for field, value in (("candidate_commit", "a" * 40), ("cohort_sha", "a" * 64),
                             ("artifact_sha", "a" * 64), ("protocol_sha", "a" * 64),
                             ("device_code", "DEVICE-B")):
            with self.subTest(field=field):
                packet = complete_claims()
                packet["context"][field] = value
                result = review.inspect(packet)
                self.assertEqual(result["status"], "HOLD")
                self.assertIn("MISMATCH_RIGHTS", result["blockers"])
                self.assertIn("MISMATCH_DEVICE", result["blockers"])
                self.assertIn("MISMATCH_SPECIALIST", result["blockers"])

    def test_real_pixel_change_and_insufficient_review_always_hold(self):
        for name in ("protected_pixels", "outside_pixels"):
            with self.subTest(name=name):
                packet = complete_claims()
                packet["samples"][0][name] = 1
                self.assertIn("PIXEL_BOUNDARY_FAILURE", review.inspect(packet)["blockers"])
        packet = complete_claims()
        packet["samples"][0]["ratings"]["identity"] = "INSUFFICIENT"
        self.assertIn("VISUAL_REVIEW_NOT_PASSED", review.inspect(packet)["blockers"])

    def test_controls_require_the_exact_negative_result(self):
        for case, expected in review.NEGATIVES.items():
            for invalid in ("NOT_RUN", "REVIEW_ONLY", "REJECTED" if expected == "BLOCKED" else "BLOCKED"):
                with self.subTest(case=case, control=invalid):
                    packet = complete_claims()
                    packet["controls"][case] = invalid
                    self.assertIn("CONTROL_" + case, review.inspect(packet)["blockers"])

    def test_coverage_and_latency_are_checked_separately(self):
        packet = complete_claims()
        packet["samples"] = []
        self.assertEqual(review.inspect(packet)["underfilled_groups"], 1)
        packet = complete_claims()
        packet["samples"][0]["latency_ms"] = 101
        self.assertIn("LATENCY_OVER_PLAN", review.inspect(packet)["blockers"])

    def test_p95_in_a_small_group_cannot_hide_in_overall_result(self):
        packet = complete_claims()
        fast = packet["samples"][0]
        packet["samples"] = [{**fast, "sample_id": f"SAMPLE-{index}"} for index in range(20)]
        slow_axes = {**fast["axes"], "angle": "SIDE"}
        packet["coverage_plan"]["groups"].append({"axes": slow_axes, "minimum": 1})
        packet["context"]["coverage_plan_sha"] = review.context_hash(packet["coverage_plan"])
        packet["samples"].append({**fast, "sample_id": "SAMPLE-SLOW", "axes": slow_axes, "latency_ms": 200})
        result = review.inspect(packet)
        self.assertEqual(result["p95_ms_nearest_rank"], 100)
        self.assertEqual(result["groups_over_latency_budget"], 1)
        self.assertIn("GROUP_LATENCY_OVER_PLAN", result["blockers"])

    def test_bad_ordinal_and_payload_fields_are_not_accepted(self):
        for mutate in (
            lambda packet: packet["samples"][0].update(outside_pixels=False),
            lambda packet: packet["samples"][0].update(image="data:image/png;base64,AA=="),
            lambda packet: packet["samples"][0].update(sample_id="https://example.org/photo"),
            lambda packet: packet["samples"].append(copy.deepcopy(packet["samples"][0])),
        ):
            with self.subTest(mutate=mutate):
                packet = complete_claims()
                mutate(packet)
                with self.assertRaises(review.InvalidPacket):
                    review.inspect(packet)

    def test_post_run_claims_do_not_survive_rewritten_measurements(self):
        packet = complete_claims()
        packet["samples"][0]["latency_ms"] = 50
        result = review.inspect(packet)
        self.assertIn("OBSERVATIONS_MISMATCH_DEVICE", result["blockers"])
        self.assertIn("OBSERVATIONS_MISMATCH_SPECIALIST", result["blockers"])
        self.assertNotIn("MISMATCH_RIGHTS", result["blockers"])

    def test_duplicate_json_keys_are_invalid(self):
        with self.assertRaisesRegex(review.InvalidPacket, "DUPLICATE_JSON_KEY"):
            json.loads('{"schema":"one","schema":"two"}', object_pairs_hook=review.reject_duplicate_keys)
