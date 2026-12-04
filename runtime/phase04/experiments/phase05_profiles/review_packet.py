"""Recompute a fictional review receipt; never authenticates people or approvals."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .planner import load_profiles, plan

ARCHETYPE = "barber-cut"
SCHEMA = "abc.haircut.review-receipt.v1"
MAX_PACKET = 8192


def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
                                     ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()


def build_packet(history, *, registry=None):
    reg = registry or load_profiles()
    version, profile_hash, profiles = reg
    if not isinstance(history,list) or not 1 <= len(history) <= 12:
        raise ValueError("invalid fictional answer history")
    profile = profiles[ARCHETYPE]
    answers = []
    for step in history:
        if type(step) is not list or len(step)!=2 or any(type(value) is not str for value in step):
            raise ValueError("invalid answer pair")
        field,value = step
        pending = plan(ARCHETYPE,answers,registry=reg)
        if pending["status"]!="NEEDS_QUESTION" or pending["next_question"]!=field:
            raise ValueError("answer was out of sequence or after a stop")
        if value not in profile[field]["allowed_values"]:
            raise ValueError("invalid reviewed choice")
        answers.append({"archetype":ARCHETYPE,"field":field,"value":value,
                        "source":profile[field]["source"]})

    outcome = plan(ARCHETYPE,answers,registry=reg)
    if outcome["status"]!="REVIEW_INPUTS_COMPLETE":
        raise ValueError("only completed, non-blocked review inputs can produce a receipt")
    receipt = {
        "schema":SCHEMA,
        "scope":"SYNTHETIC_DEVELOPMENT_ONLY",
        "service":ARCHETYPE,
        "profile_version":version,
        "profile_file_sha256":profile_hash,
        "answer_trace":answers,
        "skipped_not_relevant":outcome["skipped_not_relevant"],
        "disposition":"REVIEW_INPUTS_COMPLETE",
        "human_review_attested":False,
        "production_release_allowed":False,
        "recommended_action":None,
    }
    return {**receipt,"receipt_sha256":_hash(receipt)}


def verify_packet(packet):
    if type(packet) is not dict or type(packet.get("answer_trace")) is not list:
        raise ValueError("invalid receipt")
    history = []
    for row in packet["answer_trace"]:
        if type(row) is not dict or set(row)!={"archetype","field","value","source"}:
            raise ValueError("invalid receipt field")
        history.append([row["field"],row["value"]])
    expected = build_packet(history)
    if _hash(packet)!=_hash(expected):
        raise ValueError("receipt differs from the local canonical profile and trace")
    return {"verified":"SYNTHETIC_RECEIPT_CONSISTENCY_ONLY",
            "receipt_sha256":expected["receipt_sha256"],
            "human_review_attested":False,"production_release_allowed":False}


def _unique(items):
    obj={}
    for name,value in items:
        if name in obj:
            raise ValueError("duplicate JSON key")
        obj[name]=value
    return obj


def read_packet(path):
    with path.open("rb") as file:
        payload=file.read(MAX_PACKET+1)
    if len(payload)>MAX_PACKET:
        raise ValueError("receipt exceeds local size bound")
    return json.loads(payload.decode("utf-8"),object_pairs_hook=_unique)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt",type=Path)
    args=parser.parse_args()
    try:
        result=verify_packet(read_packet(args.receipt))
    except (ValueError,TypeError,OSError) as exc:
        parser.exit(2,f"Receipt rejected: {exc}\n")
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
