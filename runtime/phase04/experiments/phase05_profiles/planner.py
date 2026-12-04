"""Deterministic, synthetic-only PQ-06 review harness, not a runtime adapter."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

PROFILE_FILE = Path(__file__).with_name("profiles.json")
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
TOKEN = re.compile(r"[A-Z][A-Z0-9_]{0,35}\Z")
AUTHORS = {"SELF_REPORTED", "SPECIALIST_RECORDED"}


def load_profiles(path=PROFILE_FILE):
    data = path.read_bytes()
    doc = json.loads(data)
    if set(doc) != {"schema","profiles_version","profiles"} or doc["schema"] != "abc.p05.scenario-profiles.v1":
        raise ValueError("unsupported review profile schema")
    profiles = {}
    for profile in doc["profiles"]:
        name = profile["archetype"]
        if (not IDENTIFIER.fullmatch(name) or name in profiles
                or profile["activation"] != "DISABLED_SYNTHETIC_ONLY"
                or not 1 <= len(profile["questions"]) <= 12):
            raise ValueError("invalid synthetic profile")
        known = {}
        for item in profile["questions"]:
            field = item["field"]
            values = item["allowed_values"]
            stop = item["stop_values"]
            prereq = item["when"]
            if (not IDENTIFIER.fullmatch(field) or field in known or type(item["priority"]) is not int
                    or not 1 <= item["priority"] <= 100 or type(item["critical"]) is not bool
                    or item["source"] not in AUTHORS or not values or len(values) != len(set(values))
                    or not all(TOKEN.fullmatch(val) for val in values)
                    or not set(stop) <= set(values)
                    or (item["critical"] and ("UNKNOWN" not in stop or prereq is not None))
                    or not isinstance(item["prompt"],str) or not 1 <= len(item["prompt"]) <= 200):
                raise ValueError("invalid question definition")
            if prereq is not None and (set(prereq) != {"field","value"}
                    or prereq["field"] not in known
                    or known[prereq["field"]]["when"] is not None
                    or prereq["value"] not in known[prereq["field"]]["allowed_values"]):
                raise ValueError("invalid conditional question")
            known[field] = item
        if not any(q["critical"] for q in known.values()):
            raise ValueError("critical profile fields required")
        profiles[name] = known
    return doc["profiles_version"], hashlib.sha256(data).hexdigest(), profiles


def plan(archetype, evidence, *, registry=None):
    """Read synthetic evidence rows; no side effect or approved clinical inference."""
    version, digest, profiles = registry or load_profiles()
    if archetype not in profiles or not isinstance(evidence,list) or len(evidence) > 40:
        raise ValueError("unknown archetype or unsupported evidence")
    known = profiles[archetype]
    accepted = {field:set() for field in known}
    ignored = 0
    for item in evidence:
        if (not isinstance(item,dict) or set(item) != {"archetype","field","value","source"}
                or any(type(v) is not str or len(v)>48 for v in item.values())):
            raise ValueError("invalid structured evidence")
        if item["archetype"] != archetype:
            ignored += 1
            continue
        q = known.get(item["field"])
        if q is None or item["value"] not in q["allowed_values"]:
            raise ValueError("unknown answer field or value")
        if item["source"] != q["source"]:
            ignored += 1
            continue
        accepted[q["field"]].add(item["value"])

    order = sorted(known,key=lambda field:(not known[field]["critical"],-known[field]["priority"],field))
    eligible = [f for f in order if known[f]["when"] is None or
                accepted[known[f]["when"]["field"]] == {known[f]["when"]["value"]}]
    blocked = [f for f in eligible if known[f]["critical"] and
               (len(accepted[f]) > 1 or accepted[f].intersection(known[f]["stop_values"]))]
    missing_critical = [f for f in eligible if known[f]["critical"] and not accepted[f]]
    conflicts = [f for f in eligible if not known[f]["critical"] and len(accepted[f]) > 1]
    pending = [f for f in eligible if not accepted[f]]
    candidate = None
    if blocked:
        stage, fields = "SPECIALIST_REVIEW_REQUIRED",blocked
    elif missing_critical:
        stage, fields, candidate = "NEEDS_QUESTION",missing_critical,missing_critical[0]
    elif conflicts:
        stage, fields = "CONTRADICTION_REVIEW_REQUIRED",conflicts
    elif pending:
        stage, fields, candidate = "NEEDS_QUESTION",pending,pending[0]
    else:
        stage, fields = "REVIEW_INPUTS_COMPLETE",[]
    return {
        "profile":archetype,"version":version,"profile_file_sha256":digest,
        "status":stage,"reason_fields":fields,"next_question":candidate,
        "skipped_not_relevant":[f for f in order if f not in eligible],
        "ignored_unscoped_or_untrusted_inputs":ignored,
        "recommended_action":None,"production_release_allowed":False,
    }
