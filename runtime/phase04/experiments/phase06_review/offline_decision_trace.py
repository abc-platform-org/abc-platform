"""Replay the fictional haircut refusal boundary. No engine is dispatched."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from experiments.phase05_profiles.build_pilot_preview import build_graph
from experiments.phase05_profiles.review_packet import read_packet

from . import evidence_readiness as evidence
from . import haircut_knowledge as knowledge
from . import specialist_review_intake as intake

SCHEMA = "abc.phase06.offline-decision-trace.v1"
MANIFEST = intake.ROOT / "governance/abc_phase06_haircut_specialist_review_manifest.v1.review.json"


def digest(value):
    return intake.sha256(intake.canonical(value))


def replay(packet):
    """Return a deterministic diagnostic, never a RecommendationSet or LookSpec."""
    report = evidence.evaluate(packet)
    manifest = intake.build_manifest()
    if manifest != intake.read_bounded(MANIFEST):
        raise ValueError("REVIEW_MANIFEST_DRIFT")
    receipt = report["upstream_receipt_sha256"]
    if (receipt not in manifest["fixture_receipt_sha256"]
            or report["profile_version"] != manifest["profile_version"]
            or report["profile_file_sha256"] != manifest["profile_sha256"]):
        raise ValueError("RECEIPT_NOT_PINNED")
    sources = knowledge.audit(report)
    missing = sorted(item["code"] for item in report["missing_evidence"])
    if (report["status"] != "BLOCKED_MISSING_EVIDENCE"
            or report["human_review_attested"] is not False
            or report["production_release_allowed"] is not False
            or report["recommended_action"] is not None
            or not missing
            or sources["status"] != "BLOCKED_NO_APPROVED_KNOWLEDGE"
            or sources["catalog_sha256"] != manifest["catalog_sha256"]
            or set(sources["sources"]) != set(manifest["sources"])
            or any(item["approved_for_product"] is not False for item in sources["sources"].values())):
        raise ValueError("UNEXPECTED_AUTHORITY_STATE")
    result = {
        "schema": SCHEMA,
        "scope": evidence.SCOPE,
        "service": manifest["service"],
        "profile_version": manifest["profile_version"],
        "review_manifest_sha256": manifest["manifest_sha256"],
        "receipt_sha256": receipt,
        "stages": [
            {"engine": "ENG-03", "state": "SYNTHETIC_RECEIPT_REPLAYED", "sha256": receipt},
            {"engine": "ENG-04", "state": "SYNTHETIC_OBSERVATIONS_ONLY",
             "sha256": digest(report), "human_observation_verified": False},
            {"engine": "ENG-05", "state": "NO_APPROVED_KNOWLEDGE", "sha256": digest(sources)},
            {"engine": "ENG-06", "state": "ABSTAINED_MISSING_EVIDENCE", "missing_evidence": missing},
            {"engine": "ENG-07", "state": "NOT_DISPATCHED"},
        ],
        "recommendation": None,
        "look_spec": None,
        "downstream_dispatch_authorized": False,
        "customer_release_authorized": False,
    }
    return {**result, "trace_sha256": digest(result)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--fixture", action="store_true", help="Replay all six pinned fixtures")
    group.add_argument("--receipt", type=Path, help="Replay one pinned fictional JSON receipt")
    args = parser.parse_args()
    try:
        if args.fixture:
            traces = sorted((replay(node["review_receipt"])
                             for node in build_graph()["nodes"].values() if "review_receipt" in node),
                            key=lambda row: row["receipt_sha256"])
            if not traces or len({row["receipt_sha256"] for row in traces}) != len(traces):
                raise ValueError("INVALID_FIXTURE_SET")
        else:
            traces = [replay(read_packet(args.receipt))]
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        parser.exit(2, "Rejected: invalid, stale, or inconsistent offline evidence\n")
    print(json.dumps(traces, indent=2, sort_keys=True))
    return 3  # A diagnostic was produced; downstream remains blocked.


if __name__ == "__main__":
    raise SystemExit(main())
