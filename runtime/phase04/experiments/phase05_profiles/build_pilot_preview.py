"""Generate the standalone fictional haircut walkthrough from the PQ-06 planner."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .planner import load_profiles, plan
from .review_packet import build_packet

ARCHETYPE = "barber-cut"
BASE = Path(__file__).parent
TEMPLATE = BASE / "pilot_template.html"
DEFAULT_OUTPUT = BASE / "abc-haircut-pilot.fa.html"


def build_graph():
    registry=load_profiles()
    version,digest,profiles=registry
    profile=profiles[ARCHETYPE]
    nodes={}
    def visit(history,*,with_conflicts=True):
        key=json.dumps(history,separators=(",",":"))
        if key in nodes:
            return key
        inputs=[{"archetype":ARCHETYPE,"field":field,"value":value,
                 "source":profile[field]["source"]} for field,value in history]
        stage=plan(ARCHETYPE,inputs,registry=registry)
        if stage["recommended_action"] is not None or stage["production_release_allowed"]:
            raise ValueError("walkthrough cannot recommend or authorize any action")
        field=stage["next_question"]
        record={"stage":stage["status"],"next":field,"skips":stage["skipped_not_relevant"],
                "reason_fields":stage["reason_fields"],
                "history":history,"answers":{},"conflicts":{}}
        if stage["status"]=="REVIEW_INPUTS_COMPLETE":
            record["review_receipt"]=build_packet(history,registry=registry)
        nodes[key]=record
        if field is not None and with_conflicts:
            for answer in profile[field]["allowed_values"]:
                record["answers"][answer]=visit([*history,[field,answer]])
        if with_conflicts and stage["status"] in {"NEEDS_QUESTION","REVIEW_INPUTS_COMPLETE"}:
            for prev,selected in history:
                for alternative in profile[prev]["allowed_values"]:
                    if alternative!=selected:
                        target=visit([*history,[prev,alternative]],with_conflicts=False)
                        if nodes[target]["stage"] not in {"SPECIALIST_REVIEW_REQUIRED",
                                                         "CONTRADICTION_REVIEW_REQUIRED"}:
                            raise ValueError("conflicting evidence failed to stop the walkthrough")
                        record["conflicts"][prev+"|"+alternative]=target
        return key

    root=visit([])
    return {"pilot":ARCHETYPE,"type":"SYNTHETIC_REVIEW_ONLY","version":version,"source_sha256":digest,
            "field_sources":{field:q["source"] for field,q in profile.items()},
            "entry":root,"nodes":nodes}


def render():
    graph=build_graph()
    script=json.dumps(graph,ensure_ascii=False,sort_keys=True,separators=(",",":")).replace("<","\\u003c")
    template=TEMPLATE.read_text(encoding="utf-8")
    if template.count("__ABC_GRAPH__")!=1:
        raise ValueError("preview template requires one graph placeholder")
    return template.replace("__ABC_GRAPH__",script)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=DEFAULT_OUTPUT)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    data=render().encode("utf-8")
    if args.check:
        if args.output.read_bytes()!=data:
            raise SystemExit("preview is not byte-identical to the generated graph")
    else:
        args.output.write_bytes(data)
    print(f"Verified offline fixture graph: {len(build_graph()['nodes'])} states.")


if __name__=="__main__":
    main()
