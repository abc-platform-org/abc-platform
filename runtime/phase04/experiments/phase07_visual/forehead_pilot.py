"""Offline pilot metadata verifier; never reads frames, signs consent or authorizes ingest."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from .review_preflight import (
    SHA, MAX_BYTES, MAX_ROWS, InvalidPacket, context_hash, fields, number, reject_duplicate_keys, token,
)
from . import trial_intake

SCHEMA="ABC-L07-FOREHEAD-PILOT-v1"
SPLITS=("DEVELOPMENT_CHECK","HOLDOUT")
CONTROLS={"PROTECTED_PIXEL":"REJECTED","MIXED_PIXEL":"REJECTED","CONSENT_REVOKED":"BLOCKED",
          "EXPIRED_GRANT":"BLOCKED","NON_PORTRAIT":"BLOCKED","NO_NETWORK":"BLOCKED",
          "DELETE_ARTIFACTS":"VERIFIED"}
STRATA={"FINE_FRINGE","CURL_OR_COIL","LOW_LIGHT","SKIN_MARK"}
PER_CASE_COVERAGE=85
MIN_SUBJECTS={"DEVELOPMENT_CHECK":4,"HOLDOUT":4}

def bounded(rows,label):
    if type(rows) is not list or len(rows)>MAX_ROWS:
        raise InvalidPacket(label)
    return rows

def check_plan(packet,at):
    fields(packet,"schema intake plan ratification votes observations controls","BAD_PILOT_FIELDS")
    if packet["schema"]!=SCHEMA:raise InvalidPacket("BAD_PILOT_SCHEMA")
    intake=trial_intake.inspect(packet["intake"],at)
    session=packet["intake"]["session"]
    ids={r["sample_ref"]:r for r in packet["intake"]["assets"]}
    hold=Counter(intake["blocker_counts"])
    plan=packet["plan"]
    fields(plan,"lock_utc model_freeze_utc model_operator_ref second_reviewer_ref assignments","BAD_PLAN")
    freeze=trial_intake.instant(plan["model_freeze_utc"])
    locked=trial_intake.instant(plan["lock_utc"])
    start=trial_intake.instant(session["start_utc"]);end=trial_intake.instant(session["end_utc"])
    if not locked<=start<=freeze<end:
        hold["BAD_FREEZE_ORDER"]+=1
    if not token(plan["model_operator_ref"]) or not token(plan["second_reviewer_ref"]):
        raise InvalidPacket("BAD_INDEPENDENT_ROLES")
    first=session["specialist_ref"]
    second=plan["second_reviewer_ref"]
    if len({first,second,session["steward_ref"],plan["model_operator_ref"]})!=4:
        hold["ROLE_COLLISION"]+=1
    plan_sha=context_hash(plan)
    run_sha=context_hash(session)
    assignment={}
    subjects=defaultdict(set)
    stratum=defaultdict(set)
    for row in bounded(plan["assignments"],"BAD_ASSIGNMENT_ROWS"):
        fields(row,"sample_ref subject_ref split strata","BAD_ASSIGNMENT")
        s=row["sample_ref"];sub=row["subject_ref"];split=row["split"]
        if not token(s) or not token(sub) or split not in SPLITS:
            raise InvalidPacket("BAD_ASSIGNMENT_VALUE")
        if s in assignment:raise InvalidPacket("DUPLICATE_ASSIGNMENT")
        strata=bounded(row["strata"],"BAD_STRATA")
        if not strata or any(type(x) is not str or x not in STRATA for x in strata) or len(set(strata))!=len(strata):
            raise InvalidPacket("BAD_STRATA")
        assignment[s]=row
        subjects[sub].add(split)
        for x in strata:stratum[split].add(x)
    if set(assignment)!=set(ids):hold["ASSIGNMENTS_DO_NOT_MATCH_ROSTER"]+=1
    if any(len(x)!=1 for x in subjects.values()):hold["SUBJECT_SPLIT_LEAKAGE"]+=1
    for split in SPLITS:
        if sum(x=={split} for x in subjects.values())<MIN_SUBJECTS[split]:
            hold["INSUFFICIENT_DISTINCT_SUBJECTS"]+=1
        if stratum[split]!=STRATA:hold["MISSING_REQUIRED_STRATUM"]+=1

    rat=packet["ratification"]
    if rat is None:hold["ORIGINAL_RIGHTS_AND_ROOM_UNVERIFIED"]+=1
    else:
        fields(rat,"session_sha plan_sha rights_receipt_sha venue_receipt_sha reviewed_by","BAD_RATIFICATION")
        if not all(token(rat[k],SHA) for k in ("session_sha","plan_sha","rights_receipt_sha","venue_receipt_sha")) or not token(rat["reviewed_by"]):
            raise InvalidPacket("BAD_RATIFICATION")
        if rat["session_sha"]!=run_sha or rat["plan_sha"]!=plan_sha or rat["reviewed_by"]!=session["steward_ref"]:
            hold["RATIFICATION_BINDING_MISMATCH"]+=1

    blinded={}
    for v in bounded(packet["votes"],"BAD_VOTE_ROWS"):
        fields(v,"sample_ref reviewer_ref image_sha labels_sha plan_sha signed_utc blinded","BAD_VOTE")
        ref=v["sample_ref"]; reviewer=v["reviewer_ref"]
        if not token(ref) or not token(reviewer) or any(not token(v[k],SHA) for k in ("image_sha","labels_sha","plan_sha")):
            raise InvalidPacket("BAD_VOTE_DIGEST")
        key=(ref,reviewer)
        if key in blinded:raise InvalidPacket("DUPLICATE_VOTE")
        t=trial_intake.instant(v["signed_utc"])
        if (ref not in ids or reviewer not in (first,second) or v["plan_sha"]!=plan_sha or
                v["image_sha"]!=ids[ref]["image_sha"] or v["blinded"] is not True or not locked<=t<=freeze or t>at):
            hold["BLIND_REVIEW_UNBOUND"]+=1
            continue
        blinded[key]=v
    if len(blinded)!=2*len(ids):hold["MISSING_BLIND_REVIEW"]+=1

    actual={}
    for o in bounded(packet["observations"],"BAD_OBSERVATION_ROWS"):
        fields(o,"sample_ref run_sha model_sha image_sha labels_a_sha labels_b_sha observed_utc "
                 "eligible colored protected outside uncertain","BAD_OBSERVATION")
        k=o["sample_ref"]
        refs="run_sha model_sha image_sha labels_a_sha labels_b_sha".split()
        if not token(k) or not all(token(o[x],SHA) for x in refs):raise InvalidPacket("BAD_OBSERVATION_REF")
        if k in actual:raise InvalidPacket("DUPLICATE_OBSERVATION")
        a=blinded.get((k,first));b=blinded.get((k,second))
        if (k not in assignment or assignment[k]["split"]!="HOLDOUT" or not a or not b or
                o["run_sha"]!=run_sha or o["model_sha"]!=session["artifact_sha"] or o["image_sha"]!=ids[k]["image_sha"] or
                o["labels_a_sha"]!=a["labels_sha"] or o["labels_b_sha"]!=b["labels_sha"] or
                not freeze<=trial_intake.instant(o["observed_utc"])<end or trial_intake.instant(o["observed_utc"])>at):
            hold["OBSERVATION_NOT_BOUND_OR_NOT_HELD_OUT"]+=1
            continue
        measures=("eligible","colored","protected","outside","uncertain")
        if not all(number(o[x],0,1024**2) for x in measures) or o["colored"]>o["eligible"]:
            raise InvalidPacket("BAD_PIXEL_COUNTS")
        actual[k]=o
        if o["protected"] or o["outside"] or o["uncertain"]:
            hold["UNSAFE_PIXEL_CHANGE"]+=1
        if o["eligible"]<32 or o["colored"]*100<PER_CASE_COVERAGE*o["eligible"]:
            hold["INSUFFICIENT_PER_CASE_COVERAGE"]+=1
    if set(actual)!={k for k,a in assignment.items() if a["split"]=="HOLDOUT"}:
        hold["MISSING_HELDOUT_OBSERVATIONS"]+=1

    controls=packet["controls"]
    fields(controls," ".join(CONTROLS),"BAD_CONTROL_MANIFEST")
    for k,want in CONTROLS.items():
        if controls[k]!=want:hold["CONTROL_NOT_CONFIRMED"]+=1

    # Shape verification only. Never echo identifiers, digests, timestamps or images.
    return dict(status="HOLD" if hold else "METADATA_COMPLETE_ORIGINAL_EVIDENCE_REVIEW_REQUIRED",
        blockers=dict(sorted(hold.items())),samples=len(ids),heldout_observations=len(actual),
        training_authorized=False,real_media_ingest_authorized=False,phase_07_accepted=False,
        customer_release_authorized=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("metadata",type=Path);p.add_argument("--at",required=True)
    a=p.parse_args()
    try:
        with a.metadata.open("rb") as f:raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise InvalidPacket("PILOT_METADATA_TOO_LARGE")
        value=check_plan(json.loads(raw,object_pairs_hook=reject_duplicate_keys),trial_intake.instant(a.at))
    except (InvalidPacket, ValueError, OSError, RecursionError):
        print(json.dumps({"status":"INVALID","real_media_ingest_authorized":False}))
        return 2
    print(json.dumps(value,indent=2))
    return 1 if value["status"]=="HOLD" else 0
if __name__=="__main__":sys.exit(main())
