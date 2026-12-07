"""Validate metadata for ABC phase 07 review. Never opens image or evidence URLs."""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SCHEMA = "ABC-L07-03-REVIEW-PACKET-v1"
AXES = ("light", "angle", "skin_tone", "hair_texture", "occlusion")
DIMENSIONS = ("identity", "hairline", "look_fidelity", "blend", "artifacts")
PROOFS = ("rights", "device", "specialist")
NEGATIVES = {
    "EXTERIOR_PIXEL": "REJECTED",
    "PROTECTED_PIXEL": "REJECTED",
    "CONSENT_WITHDRAWN": "BLOCKED",
    "CONSENT_EXPIRED": "BLOCKED",
    "NETWORK_LOST": "BLOCKED",
    "UNSUPPORTED_EDIT": "BLOCKED",
}
MAX_BYTES = 256 * 1024
MAX_ROWS = 240
ID = re.compile(r"[A-Z][A-Z0-9-]{1,47}")
SHA = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


class InvalidPacket(ValueError):
    """Report a bounded diagnostic, never an input value."""


def fields(obj, keys, code):
    if type(obj) is not dict or set(obj) != set(keys.split()):
        raise InvalidPacket(code)


def token(value, pattern=ID):
    return type(value) is str and pattern.fullmatch(value) is not None


def number(value, low, high):
    return type(value) is int and low <= value <= high


def position(axes):
    fields(axes, " ".join(AXES), "BAD_AXES")
    values = tuple(axes[key] for key in AXES)
    if not all(token(value) for value in values):
        raise InvalidPacket("BAD_AXIS_CODE")
    return values


def context_hash(context):
    """Bind review claims to the exact build, cohort, device and protocol."""
    canonical = json.dumps(context, sort_keys=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(canonical).hexdigest()


def nearest_p95(values):
    return sorted(values)[(95 * len(values) + 99) // 100 - 1] if values else None


def inspect(packet):
    fields(packet, "schema context coverage_plan proofs samples controls", "BAD_PACKET_FIELDS")
    if packet["schema"] != SCHEMA:
        raise InvalidPacket("BAD_SCHEMA")
    context = packet["context"]
    fields(context, "scope candidate_commit artifact_sha cohort_sha protocol_sha coverage_plan_sha device_code engine", "BAD_CONTEXT")
    if context["scope"] not in ("SYNTHETIC", "REPRESENTATIVE") or context["engine"] not in (
        "FIXED_FIXTURE", "SERVICE_AWARE_CANDIDATE"
    ):
        raise InvalidPacket("BAD_SCOPE")
    if not token(context["candidate_commit"], COMMIT) or not all(
        token(context[key], SHA) for key in ("artifact_sha", "cohort_sha", "protocol_sha", "coverage_plan_sha")
    ) or not token(context["device_code"]):
        raise InvalidPacket("BAD_CONTEXT_REFERENCE")
    binding = context_hash(context)
    blockers = []

    proofs = packet["proofs"]
    fields(proofs, " ".join(PROOFS), "BAD_PROOFS")
    known_refs = set()
    for purpose, proof in proofs.items():
        if proof is None:
            blockers.append("MISSING_" + purpose.upper())
            continue
        expected_fields = "receipt_id receipt_sha context_sha"
        if purpose != "rights":
            expected_fields += " observations_sha"
        fields(proof, expected_fields, "BAD_PROOF")
        if not token(proof["receipt_id"]) or not all(
            token(proof[key], SHA) for key in ("receipt_sha", "context_sha")
        ):
            raise InvalidPacket("BAD_PROOF_REFERENCE")
        if proof["receipt_id"] in known_refs:
            raise InvalidPacket("DUPLICATE_PROOF_REFERENCE")
        known_refs.add(proof["receipt_id"])
        if proof["context_sha"] != binding:
            blockers.append("MISMATCH_" + purpose.upper())

    coverage_plan = packet["coverage_plan"]
    fields(coverage_plan, "p95_budget_ms groups", "BAD_PLAN")
    if context_hash(coverage_plan) != context["coverage_plan_sha"]:
        raise InvalidPacket("COVERAGE_PLAN_DIGEST_MISMATCH")
    budget = coverage_plan["p95_budget_ms"]
    if not number(budget, 1, 600_000):
        raise InvalidPacket("BAD_PREDECLARED_BUDGET")
    groups = coverage_plan["groups"]
    if type(groups) is not list or not 1 <= len(groups) <= MAX_ROWS:
        raise InvalidPacket("BAD_COVERAGE_SIZE")
    targets = {}
    for group in groups:
        fields(group, "axes minimum", "BAD_COVERAGE_GROUP")
        key = position(group["axes"])
        if key in targets or not number(group["minimum"], 1, MAX_ROWS):
            raise InvalidPacket("BAD_COVERAGE_MINIMUM_OR_DUPLICATE")
        targets[key] = group["minimum"]
    if sum(targets.values()) > MAX_ROWS:
        raise InvalidPacket("COVERAGE_EXCEEDS_PACKET_LIMIT")

    samples = packet["samples"]
    if type(samples) is not list or len(samples) > MAX_ROWS:
        raise InvalidPacket("BAD_SAMPLES_SIZE")
    observed, group_latencies, sample_ids = Counter(), defaultdict(list), set()
    for sample in samples:
        fields(sample, "sample_id axes outside_pixels protected_pixels latency_ms ratings", "BAD_SAMPLE")
        if not token(sample["sample_id"]) or sample["sample_id"] in sample_ids:
            raise InvalidPacket("BAD_OR_DUPLICATE_SAMPLE_ID")
        sample_ids.add(sample["sample_id"])
        key = position(sample["axes"])
        if key not in targets:
            raise InvalidPacket("UNPLANNED_COVERAGE_GROUP")
        observed[key] += 1
        if not all(number(sample[name], 0, 16_777_216) for name in ("outside_pixels", "protected_pixels")):
            raise InvalidPacket("BAD_PIXEL_COUNT")
        if sample["outside_pixels"] or sample["protected_pixels"]:
            blockers.append("PIXEL_BOUNDARY_FAILURE")
        if not number(sample["latency_ms"], 1, 600_000):
            raise InvalidPacket("BAD_LATENCY")
        group_latencies[key].append(sample["latency_ms"])
        ratings = sample["ratings"]
        fields(ratings, " ".join(DIMENSIONS), "BAD_RATINGS")
        if any(value not in ("PASS", "REJECT", "INSUFFICIENT") for value in ratings.values()):
            raise InvalidPacket("BAD_RATING_VALUE")
        if any(value != "PASS" for value in ratings.values()):
            blockers.append("VISUAL_REVIEW_NOT_PASSED")
    underfilled = sum(observed[key] < minimum for key, minimum in targets.items())
    if underfilled:
        blockers.append("COVERAGE_BELOW_PLAN")
    p95 = nearest_p95([value for group in group_latencies.values() for value in group])
    if p95 is not None and p95 > budget:
        blockers.append("LATENCY_OVER_PLAN")
    slow_groups = sum(nearest_p95(group) > budget for group in group_latencies.values())
    if slow_groups:
        blockers.append("GROUP_LATENCY_OVER_PLAN")

    controls = packet["controls"]
    fields(controls, " ".join(NEGATIVES), "BAD_CONTROLS")
    # Explicitly distinguish an expected rejection from an unobserved case.
    for control, expected in NEGATIVES.items():
        result = controls[control]
        if result not in ("REVIEW_ONLY", "REJECTED", "BLOCKED", "NOT_RUN"):
            raise InvalidPacket("BAD_CONTROL_OUTCOME")
        if result != expected:
            blockers.append("CONTROL_" + control)

    # Rights refers to the predeclared context; post-run records bind measurements too.
    observations_hash = context_hash({"samples": samples, "controls": controls})
    for purpose in ("device", "specialist"):
        proof = proofs[purpose]
        if proof is not None:
            if not token(proof["observations_sha"], SHA):
                raise InvalidPacket("BAD_OBSERVATIONS_REFERENCE")
            if proof["observations_sha"] != observations_hash:
                blockers.append("OBSERVATIONS_MISMATCH_" + purpose.upper())

    if context["scope"] == "SYNTHETIC" or context["engine"] == "FIXED_FIXTURE":
        blockers.append("FIXTURE_EVIDENCE_ONLY")

    # Matching hashes establish what the packet refers to, not whether it is true.
    # Never convert self-reported ratings, reference hashes or a schema pass to authority.
    return {
        "status": "HOLD" if blockers else "STRUCTURE_MATCHED_INDEPENDENT_VERIFICATION_REQUIRED",
        "blockers": sorted(set(blockers)),
        "coverage_groups": len(targets),
        "underfilled_groups": underfilled,
        "samples_counted": len(samples),
        "p95_ms_nearest_rank": p95,
        "groups_over_latency_budget": slow_groups,
        "independent_records_verified": False,
        "media_ingest_authorized": False,
        "phase_07_accepted": False,
        "phase_08_entry_authorized": False,
        "customer_release_authorized": False,
    }


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidPacket("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path, help="redacted JSON metadata only; no images")
    args = parser.parse_args()
    try:
        with args.metadata.open("rb") as file:
            raw = file.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise InvalidPacket("PACKET_TOO_LARGE")
        packet = json.loads(raw.decode("utf-8"), object_pairs_hook=reject_duplicate_keys)
        report = inspect(packet)
    except InvalidPacket as error:
        print(json.dumps({"status": "INVALID", "code": str(error)}))
        return 2
    except (OSError, UnicodeError, ValueError, RecursionError):
        print(json.dumps({"status": "INVALID", "code": "UNREADABLE_METADATA"}))
        return 2
    print(json.dumps(report, sort_keys=True))
    # The CLI is not a deployment or acceptance gate; HOLD is a nonzero result.
    return 1 if report["status"] == "HOLD" else 0


if __name__ == "__main__":
    sys.exit(main())
