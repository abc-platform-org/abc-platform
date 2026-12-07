"""Pre-execution review of ABC Phase 07 rights metadata; does not admit media."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import re
from pathlib import Path
import sys

from .review_preflight import (
    COMMIT, MAX_BYTES, MAX_ROWS, SHA, InvalidPacket, context_hash,
    fields, reject_duplicate_keys, token,
)

SCHEMA = "ABC-L07-PRIVATE-TRIAL-INTAKE-v1"
PURPOSE = "PRIVATE-VISUAL-QA"
PERMISSION = re.compile(r"[A-Z][A-Z_]{1,47}")
REQUIRED = frozenset({"LOCAL_TEST_READ", "TEMPORARY_COLOR_DERIVATIVE", "INDEPENDENT_REVIEW_VIEW"})


def instant(value):
    if type(value) is not str or len(value) != 20:
        raise InvalidPacket("BAD_UTC_INSTANT")
    try:
        x = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise InvalidPacket("BAD_UTC_INSTANT") from None
    if x.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise InvalidPacket("BAD_UTC_INSTANT")
    return x


def inspect(packet, checked_at):
    """Return aggregate blockers; do not expose which private participant failed."""
    fields(packet, "schema session assets grants", "BAD_INTAKE_FIELDS")
    if packet["schema"] != SCHEMA:
        raise InvalidPacket("BAD_INTAKE_SCHEMA")
    session = packet["session"]
    fields(session, "mode purpose environment candidate_commit artifact_sha protocol_sha cohort_sha "
                    "steward_ref specialist_ref local_device_ref start_utc end_utc", "BAD_SESSION")
    if session["mode"] not in ("SYNTHETIC_REHEARSAL", "REPRESENTATIVE_INTAKE"):
        raise InvalidPacket("BAD_MODE")
    if not token(session["candidate_commit"], COMMIT) or not all(token(session[k], SHA) for k in (
        "artifact_sha", "protocol_sha", "cohort_sha",
    )):
        raise InvalidPacket("BAD_RUN_BINDING")
    if not all(token(session[k]) for k in ("steward_ref", "specialist_ref", "local_device_ref")):
        raise InvalidPacket("BAD_ROLE_REF")
    start, end = instant(session["start_utc"]), instant(session["end_utc"])
    if start >= end:
        raise InvalidPacket("BAD_RUN_WINDOW")
    blockers = Counter()
    if checked_at >= end:
        blockers["RUN_WINDOW_ENDED"] += 1
    if session["steward_ref"] == session["specialist_ref"]:
        blockers["INDEPENDENT_REVIEWER_NOT_SEPARATE"] += 1
    if session["purpose"] != PURPOSE or session["environment"] != "LOCAL_PRIVATE_NO_NETWORK":
        blockers["WRONG_SCOPE_OR_ENVIRONMENT"] += 1
    binding = context_hash(session)

    listed, grants = packet["assets"], packet["grants"]
    if type(listed) is not list or type(grants) is not list or max(len(listed),len(grants)) > MAX_ROWS:
        raise InvalidPacket("BAD_INTAKE_RECORD_COUNT")
    assets, digests = {}, set()
    for row in listed:
        fields(row, "sample_ref image_sha source_kind", "BAD_ASSET")
        key = row["sample_ref"]
        if not token(key) or not token(row["image_sha"], SHA):
            raise InvalidPacket("BAD_ASSET_REF")
        if key in assets or row["image_sha"] in digests:
            raise InvalidPacket("DUPLICATE_ASSET")
        if row["source_kind"] not in ("SYNTHETIC", "CONSENTED_CAPTURE", "EXTERNALLY_LICENSED"):
            raise InvalidPacket("BAD_SOURCE_KIND")
        assets[key] = row
        digests.add(row["image_sha"])
        if row["source_kind"] == "SYNTHETIC" and session["mode"] != "SYNTHETIC_REHEARSAL":
            blockers["SYNTHETIC_AS_REPRESENTATIVE"] += 1
        if row["source_kind"] != "SYNTHETIC" and session["mode"] == "SYNTHETIC_REHEARSAL":
            blockers["REAL_ASSET_IN_SYNTHETIC_LAB"] += 1

    if not assets:
        blockers["NO_ASSET_RECORDS"] += 1
    # Pin the exact proposed roster; no silent removal or replacement of a sample.
    if context_hash(sorted(listed,key=lambda item:item["sample_ref"])) != session["cohort_sha"]:
        blockers["COHORT_REGISTRY_MISMATCH"] += 1

    tids, granted = set(), set()
    for grant in grants:
        fields(grant, "grant_ref sample_ref image_sha session_sha adult_evidence_sha permission_evidence_sha "
                      "permissions valid_from_utc expires_utc delete_by_utc revoked_utc", "BAD_GRANT")
        key = grant["sample_ref"]
        ref = grant["grant_ref"]
        if not token(key) or not token(ref) or not all(token(grant[k], SHA) for k in (
            "image_sha","session_sha","adult_evidence_sha","permission_evidence_sha",
        )):
            raise InvalidPacket("BAD_GRANT_REF")
        if ref in tids or key in granted:
            raise InvalidPacket("DUPLICATE_GRANT")
        tids.add(ref)
        granted.add(key)
        if key not in assets:
            blockers["GRANT_WITHOUT_ASSET"] += 1
        elif grant["image_sha"] != assets[key]["image_sha"]:
            blockers["GRANT_IMAGE_MISMATCH"] += 1
        if grant["session_sha"] != binding:
            blockers["GRANT_SESSION_MISMATCH"] += 1
        allowed = grant["permissions"]
        if type(allowed) is not list or not all(token(item, PERMISSION) for item in allowed):
            raise InvalidPacket("BAD_PERMISSION_LIST")
        if len(allowed) != len(REQUIRED) or set(allowed) != REQUIRED:
            blockers["MISSING_OR_EXCESS_PERMISSION"] += 1
        begins, expires, delete_by = (instant(grant[k]) for k in ("valid_from_utc","expires_utc","delete_by_utc"))
        if not begins < expires or delete_by > expires:
            blockers["INVALID_RETENTION_WINDOW"] += 1
        if begins > start or expires <= end or delete_by < end:
            blockers["GRANT_DOES_NOT_COVER_RUN"] += 1
        if grant["revoked_utc"] is not None:
            instant(grant["revoked_utc"])
            blockers["REVOCATION_RECORDED"] += 1

    # A digest/reviewer identifier is only a claim that a private record exists.
    # This helper cannot verify an evidence issuer, consent, age or authority.
    missing = set(assets)-granted
    if missing:
        blockers["MISSING_PER_ASSET_GRANT"] += len(missing)
    if session["mode"] == "SYNTHETIC_REHEARSAL":
        blockers["SYNTHETIC_ONLY"] += 1
    return {
        "status":"HOLD" if blockers else "SHAPE_MATCHED_ORIGINALS_STILL_REQUIRE_VERIFICATION",
        "blocker_counts":dict(sorted(blockers.items())),
        "asset_count":len(assets),
        "grant_count":len(granted),
        "original_authority_verified":False,
        "real_media_ingest_authorized":False,
        "phase_07_accepted":False,
        "phase_08_entry_authorized":False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata",type=Path)
    parser.add_argument("--at",help="Explicit UTC clock for reproducing a test; never an authorization")
    args=parser.parse_args()
    try:
        at=instant(args.at) if args.at is not None else datetime.now(timezone.utc)
        with args.metadata.open("rb") as file:
            raw = file.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise InvalidPacket("INTAKE_PACKET_TOO_LARGE")
        report=inspect(json.loads(raw.decode("utf-8"),object_pairs_hook=reject_duplicate_keys),at)
    except InvalidPacket as error:
        print(json.dumps({"status":"INVALID","code":str(error)}))
        return 2
    except (OSError,UnicodeError,ValueError,RecursionError):
        print(json.dumps({"status":"INVALID","code":"UNREADABLE_METADATA"}))
        return 2
    print(json.dumps(report,sort_keys=True))
    return 1 if report["status"]=="HOLD" else 0


if __name__=="__main__":
    sys.exit(main())
