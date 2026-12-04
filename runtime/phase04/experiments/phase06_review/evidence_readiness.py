"""Review a Phase 05 synthetic receipt without authorizing any next action."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from experiments.phase05_profiles.review_packet import ARCHETYPE, SCHEMA, build_packet, read_packet, verify_packet

from .haircut_knowledge import CatalogError, audit


REPORT_SCHEMA = "abc.phase06.evidence-readiness.v1"
SCOPE = "SYNTHETIC_DEVELOPMENT_ONLY"
BLOCKED_EXIT = 3
REJECTED_EXIT = 2

# This development-only interface cannot receive, verify or imply these items.
MISSING_AUTHORITY = (
    ("VERIFIED_SPECIALIST_OBSERVATION", "A simulated observation is not a verified human observation."),
    ("APPROVED_SERVICE_PROFILE", "The synthetic profile is not approved for use with customers."),
    ("APPROVED_KNOWLEDGE_SOURCE", "No version-bound approved knowledge source is present."),
    ("INDEPENDENT_ACCEPTANCE", "No independent acceptance attestation is present."),
)


class RejectedEvidence(ValueError):
    """A machine-readable rejection of the local input envelope."""


def evaluate(packet):
    if type(packet) is not dict:
        raise RejectedEvidence("INVALID_RECEIPT")
    if packet.get("schema") != SCHEMA:
        raise RejectedEvidence("UNSUPPORTED_RECEIPT_SCHEMA")
    if packet.get("scope") != SCOPE or packet.get("service") != ARCHETYPE:
        raise RejectedEvidence("UNSUPPORTED_RECEIPT_SCOPE")
    try:
        verified = verify_packet(packet)
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
        raise RejectedEvidence("RECEIPT_REPLAY_MISMATCH") from None

    checked = [
        {
            "field": row["field"],
            "provenance": (
                "SYNTHETIC_SELF_REPORT" if row["source"] == "SELF_REPORTED"
                else "SYNTHETIC_SPECIALIST_MARKER_ONLY"
            ),
            "verifies_real_fact": False,
        }
        for row in packet["answer_trace"]
    ]
    return {
        "schema": REPORT_SCHEMA,
        "scope": SCOPE,
        "status": "BLOCKED_MISSING_EVIDENCE",
        "service": ARCHETYPE,
        "profile_version": packet["profile_version"],
        "profile_file_sha256": packet["profile_file_sha256"],
        "upstream_receipt_sha256": verified["receipt_sha256"],
        "upstream_consistency_verified": True,
        "checked_inputs": checked,
        "not_required_for_fixture_path": packet["skipped_not_relevant"].copy(),
        "missing_evidence": [
            {"code": code, "why": reason} for code, reason in MISSING_AUTHORITY
        ],
        "human_review_attested": False,
        "production_release_allowed": False,
        "recommended_action": None,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", nargs="?", type=Path, help="Path to a synthetic Phase 05 JSON receipt")
    parser.add_argument("--knowledge", action="store_true", help="Include the pinned candidate-source audit")
    parser.add_argument("--snapshots", type=Path, help="Local originals: st1273.html and shbhcut007.pdf")
    parser.add_argument("--demo", action="store_true", help="Replay a built-in wholly fictional consultation")
    args = parser.parse_args(argv)
    if args.demo == (args.receipt is not None):
        parser.error("provide either a synthetic receipt path or --demo, not both")
    try:
        packet = build_packet([
            ["scalp_concern", "NOT_REPORTED"], ["observation_review_state", "RECORDED"],
            ["style_budget", "QUICK"], ["transition", "VISIBLE"],
        ]) if args.demo else read_packet(args.receipt)
    except FileNotFoundError:
        parser.exit(REJECTED_EXIT, "Rejected: MISSING_RECEIPT\n")
    except (OSError, ValueError, TypeError, RecursionError):
        parser.exit(REJECTED_EXIT, "Rejected: INVALID_RECEIPT_FILE\n")
    try:
        report = evaluate(packet)
    except RejectedEvidence as exc:
        parser.exit(REJECTED_EXIT, f"Rejected: {exc}\n")
    if args.knowledge or args.snapshots is not None:
        try:
            report["knowledge_candidates"] = audit(report, args.snapshots)
        except CatalogError as exc:
            parser.exit(REJECTED_EXIT, f"Rejected: {exc}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return BLOCKED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
