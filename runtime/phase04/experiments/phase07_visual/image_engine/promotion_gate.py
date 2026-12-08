"""Fail-closed release evidence for the synthetic contour challenge only."""
from math import isfinite

BASES = ("portrait-fixture", "light", "curl", "fringe")
VARIANTS = ("ORIGINAL", "MIRROR", "DIM", "WARM_CAST")
NEGATIVES = ("negative-blank", "negative-hairlike-texture")
REGIONS = ("crown", "left_edge", "right_edge", "roots", "tips")
REQUIRED = tuple(f"{b}:{v}" for b in BASES for v in VARIANTS) + NEGATIVES

def _zero(value):
    # In Python False == 0, but a boolean is not a pixel counter.
    return type(value) is int and value == 0

def _regional_pass(regional):
    if not isinstance(regional, dict) or regional.get("status") != "SYNTHETIC_REGIONAL_CHECK_PASS":
        return False
    zones = regional.get("rows")
    if not isinstance(zones, list) or len(zones) != len(REGIONS):
        return False
    for expected, r in zip(REGIONS, zones, strict=True):
        if not isinstance(r, dict) or r.get("region") != expected or r.get("passed") is not True:
            return False
        eligible, covered = r.get("eligible"), r.get("covered")
        if (type(eligible) is not int or type(covered) is not int or
                eligible < 32 or not 0 <= covered <= eligible or 100 * covered < 85 * eligible):
            return False
        other = tuple(r.get(k) for k in ("locked", "not_proposed", "insufficient_tone"))
        if any(type(x) is not int or x < 0 for x in other) or covered + sum(other) != eligible:
            return False
        if type(r.get("coverage")) not in (int, float) or not isfinite(r["coverage"]):
            return False
        if abs(r["coverage"] - covered/eligible) > .000051:
            return False
    return True

def adjudicate(rows):
    """An all-case gate; synthetic success can never authorize customer release."""
    identifiers = tuple(row.get("case") for row in rows if isinstance(row, dict)) if isinstance(rows, list) else ()
    if identifiers != REQUIRED or len(rows) != len(REQUIRED):
        return {"status": "NO_GO", "reason": "CASE_MANIFEST_MISMATCH",
                "customer_release_authorized": False, "phase_07_accepted": False}
    failures = []
    for row in rows:
        name = row["case"]
        host = row.get("protected_host_replay")
        if name in NEGATIVES:
            if row.get("decision") != "WITHHOLD_NO_QUALIFIED_MASK" or host is not None:
                failures.append([name, "NEGATIVE_NOT_REJECTED_AT_PROPOSAL"])
            continue
        if not isinstance(host, dict) or host.get("status") != "REVIEW_ONLY":
            failures.append([name, "NO_PROTECTED_OUTPUT"])
        elif not _zero(host.get("changed_locked")) or not _zero(host.get("changed_outside")):
            failures.append([name, "PROTECTED_OR_OUTSIDE_NOT_ZERO"])
        elif not _regional_pass(host.get("regional")):
            failures.append([name, "REGIONAL_EVIDENCE_NOT_PASSING"])
    return {"status": "NO_GO" if failures else "PASS_SYNTHETIC_ONLY",
            "failures": failures, "customer_release_authorized": False, "phase_07_accepted": False}
