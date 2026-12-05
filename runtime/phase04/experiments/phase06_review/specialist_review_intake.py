"""Offline shape and binding check for fictional haircut review metadata.

A valid packet is not an attestation. No credentials, signatures, official
source bytes, customer records or network endpoints are read by this tool.
"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re

from experiments.phase05_profiles.build_pilot_preview import ARCHETYPE, build_graph

ROOT = Path(__file__).resolve().parents[4]
CATALOG = Path(__file__).with_name("haircut_knowledge.json")
TRIAGE = ROOT / "governance/abc_phase06_haircut_source_rights_triage.v1.review.json"
BASE = "3083cb1d2436286a95094c2c76e554ea10833928"
SCHEMA = "abc.phase06.haircut-review-intake.v1"
MAX_INPUT = 16384
HEX = re.compile(r"[a-f0-9]{64}\Z")
REF = re.compile(r"review:[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
MARKET = re.compile(r"[A-Z]{2}(?:-[A-Z0-9]{2,8})?\Z")
USES = {"commercial_product","redistribution","translation_or_adaptation","knowledge_ingestion"}
SPECIALIST_CHECKS = {"human_observation","critical_stop_rules","qualified_scope","unsupported_fields_excluded"}
HOLD = {"eng05_ingestion_authorized":False,"eng06_dispatch_authorized":False,
        "customer_release_authorized":False,"human_review_attested":False,
        "external_signature_verified":False,"recommended_action":None}


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_pairs(pairs):
    value = {}
    for k, v in pairs:
        if k in value:
            raise ValueError("duplicate JSON key")
        value[k] = v
    return value


def read_bounded(path):
    with path.open("rb") as f:
        data = f.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT:
        raise ValueError("local input too large")
    return json.loads(data, object_pairs_hook=unique_pairs)


def canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def build_manifest():
    catalog_raw, triage_raw = CATALOG.read_bytes(), TRIAGE.read_bytes()
    catalog, triage = json.loads(catalog_raw), json.loads(triage_raw)
    graph = build_graph()
    if not (
        catalog["service"] == ARCHETYPE
        and sha256(catalog_raw) == triage["catalog_sha256"]
        and graph["source_sha256"] == catalog["profile_sha256"]
        and triage["scope"] == catalog["scope"]
        and set(triage["sources"]) == set(catalog["sources"])
        and sorted(triage["unsupported_fields"]) == sorted(catalog["unsupported_fields"])
        and all(triage[k] is False for k in (
            "eng05_ingestion_authorized","eng06_dispatch_authorized","customer_release_authorized"))
    ):
        raise ValueError("trusted candidate inputs drifted")
    sources = {}
    for name, item in sorted(catalog["sources"].items()):
        locator = triage["sources"][name]
        pinned, observed = item["sha256"], locator["observed_sha256"]
        capture = "EXACT_CAPTURE_MATCH" if pinned == observed else "SNAPSHOT_DIGEST_MISMATCH"
        if not (locator["expected_sha256"] == pinned
                and locator["capture_disposition"] == capture
                and locator["commercial_product_use_approved"] is False
                and locator["runtime_ingestion_approved"] is False):
            raise ValueError("source disposition inconsistent")
        sources[name] = {"pinned_sha256":pinned,"observed_sha256":observed,
                         "capture":capture,"version":item["version"]}
    fixture_receipts = sorted(n["review_receipt"]["receipt_sha256"]
                              for n in graph["nodes"].values() if "review_receipt" in n)
    if len(fixture_receipts) != len(set(fixture_receipts)):
        raise ValueError("duplicate review receipt")
    d = {"schema":"abc.phase06.haircut-review-manifest.v1","source_commit":BASE,
         "scope":catalog["scope"],"service":ARCHETYPE,"profile_sha256":graph["source_sha256"],
         "profile_version":graph["version"],"catalog_sha256":sha256(catalog_raw),
         "rights_triage_sha256":sha256(triage_raw),"pilot_market":triage["pilot_market"],
         "sources":sources,"fixture_receipt_sha256":fixture_receipts,
         "unsupported_fields":sorted(catalog["unsupported_fields"]),
         "specialist_checklist":sorted(SPECIALIST_CHECKS),"candidate_rights_uses":sorted(USES)}
    return d | {"manifest_sha256":sha256(canonical(d))}


def blank(manifest):
    return {"schema":SCHEMA,"manifest_sha256":manifest["manifest_sha256"],
            "market":None,"specialist":None,"rights":{}}


def matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def reference_blocks(meta, required_keys, today):
    if type(meta) is not dict or set(meta) != required_keys:
        return ["INVALID_SHAPE"]
    flags = []
    if not (matches(REF, meta["reviewer_ref"]) and matches(REF, meta["authority_ref"])
            and matches(HEX, meta["signed_record_sha256"])):
        flags.append("INVALID_REFERENCE")
    elif meta["reviewer_ref"] == meta["authority_ref"]:
        flags.append("SELF_ATTESTED_SCOPE")
    try:
        start, end = date.fromisoformat(meta["issued_on"]), date.fromisoformat(meta["valid_until"])
        if start.isoformat() != meta["issued_on"] or end.isoformat() != meta["valid_until"]:
            raise ValueError
    except (TypeError, ValueError):
        flags.append("INVALID_INTERVAL")
    else:
        if not start <= today < end:
            flags.append("OUTSIDE_VALIDITY_WINDOW")
    if meta["revocation_reference"] is None or not matches(REF,meta["revocation_reference"]):
        flags.append("REVOCATION_REFERENCE_MISSING")
    return flags


def evaluate(packet, manifest, *, today=None):
    today = today or date.today()
    blockers = []
    key = {"reviewer_ref","authority_ref","signed_record_sha256","issued_on","valid_until",
           "revocation_reference"}
    if type(packet) is not dict or set(packet) != set(blank(manifest)) or packet.get("schema") != SCHEMA:
        blockers.append("INTAKE_SHAPE_REJECTED")
    else:
        if packet["manifest_sha256"] != manifest["manifest_sha256"]:
            blockers.append("WRONG_MANIFEST")
        market = manifest["pilot_market"]
        if not matches(MARKET,market):
            blockers.append("PILOT_MARKET_UNSET")
        elif packet["market"] != market:
            blockers.append("MARKET_MISMATCH")
        specialist = packet["specialist"]
        if specialist is None:
            blockers.append("SPECIALIST_REVIEW_MISSING")
        else:
            required = key | {"profile_sha256","checklist","excluded_fields"}
            flags = reference_blocks(specialist,required,today)
            blockers.extend("SPECIALIST_"+k for k in flags)
            if "INVALID_SHAPE" not in flags:
                if specialist["profile_sha256"] != manifest["profile_sha256"]:
                    blockers.append("SPECIALIST_PROFILE_MISMATCH")
                if specialist["checklist"] != manifest["specialist_checklist"]:
                    blockers.append("SPECIALIST_CHECKLIST_INCOMPLETE")
                if specialist["excluded_fields"] != manifest["unsupported_fields"]:
                    blockers.append("UNSUPPORTED_FIELDS_NOT_EXCLUDED")
        records = packet["rights"]
        if type(records) is not dict:
            blockers.append("RIGHTS_SHAPE_REJECTED")
            records = {}
        if set(records) - set(manifest["sources"]):
            blockers.append("UNKNOWN_SOURCE")
        for name, src in manifest["sources"].items():
            if src["capture"] != "EXACT_CAPTURE_MATCH":
                blockers.append(name+":CAPTURE_DRIFT_REQUIRES_NEW_REVIEW")
            if name not in records:
                blockers.append(name+":RIGHTS_REVIEW_MISSING")
                continue
            rec = records[name]
            flags = reference_blocks(rec,key|{"source_sha256","uses","market"},today)
            blockers.extend(name+":"+k for k in flags)
            if "INVALID_SHAPE" not in flags:
                if rec["source_sha256"] != src["pinned_sha256"]:
                    blockers.append(name+":SOURCE_DIGEST_MISMATCH")
                if rec["uses"] != manifest["candidate_rights_uses"]:
                    blockers.append(name+":RIGHTS_SCOPE_INCOMPLETE")
                if rec["market"] != market:
                    blockers.append(name+":MARKET_MISMATCH")
                if type(specialist) is dict and (
                    rec["reviewer_ref"] == specialist.get("reviewer_ref")
                    or rec["signed_record_sha256"] == specialist.get("signed_record_sha256")
                ):
                    blockers.append(name+":REVIEWER_OR_EVIDENCE_NOT_SEPARATE")
    status = "BLOCKED_INCOMPLETE_REVIEW_PACKET" if blockers else "STRUCTURE_READY_FOR_INDEPENDENT_VERIFICATION_ONLY"
    return {"schema":"abc.phase06.haircut-review-intake-report.v1","status":status,
            "manifest_sha256":manifest["manifest_sha256"],"blockers":blockers,
            "independent_signature_and_authority_review_required":True,**HOLD}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--manifest", action="store_true")
    group.add_argument("--blank", action="store_true")
    group.add_argument("--check", type=Path)
    args = parser.parse_args()
    try:
        manifest = build_manifest()
        data = manifest if args.manifest else blank(manifest) if args.blank else evaluate(
            read_bounded(args.check),manifest)
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        parser.exit(2,"Rejected: invalid or inconsistent review inputs\n")
    print(json.dumps(data,indent=2,sort_keys=True))
    return 3 if args.check else 0


if __name__ == "__main__":
    raise SystemExit(main())
