"""Run a fixed local witness across the six synthetic P05 scenario archetypes."""
from __future__ import annotations

import json

from .planner import load_profiles, plan

ARCHETYPES = {
    "barber-cut","haircut-styling","beard-grooming",
    "hair-color-preview","makeup-visual","nails-visual",
}


def run():
    registry = load_profiles()
    version, digest, profiles = registry
    if set(profiles) != ARCHETYPES:
        raise ValueError("six specific archetypes are required")
    results = []
    for name, questions in profiles.items():
        first, review, prefer, direction, detail = questions

        def row(field,value,index=name,author=None):
            return {"archetype":index,"field":field,"value":value,
                    "source":author or questions[field]["source"]}

        addressed=[row(first,"NOT_REPORTED"),row(review,"RECORDED")]
        old, new=questions[prefer]["allowed_values"]
        choice, alt=questions[direction]["allowed_values"]
        preference=row(prefer,old)
        start=addressed+[preference]
        other=next(label for label in profiles if label!=name)
        cases=[
            ("missing-critical",[],"NEEDS_QUESTION",first),
            ("needs-qualified-observation",[row(first,"NOT_REPORTED")],"NEEDS_QUESTION",review),
            ("known-not-repeated", addressed+[addressed[0]],"NEEDS_QUESTION",prefer),
            ("untrusted-observation",[addressed[0],row(review,"RECORDED",author="INFERRED")],
              "NEEDS_QUESTION",review),
            ("foreign-scope-cannot-cover-gap",[row(first,"NOT_REPORTED",index=other)]+addressed[1:],
              "NEEDS_QUESTION",first),
            ("unknown-critical",[row(first,"UNKNOWN")],"SPECIALIST_REVIEW_REQUIRED",None),
            ("reported-concern",[row(first,"REPORTED")],"SPECIALIST_REVIEW_REQUIRED",None),
            ("critical-conflict",addressed+[row(first,"REPORTED")],"SPECIALIST_REVIEW_REQUIRED",None),
            ("preference-conflict",start+[row(prefer,new)],"CONTRADICTION_REVIEW_REQUIRED",None),
            ("conditional-relevant",start+[row(direction,choice)],"NEEDS_QUESTION",detail),
            ("conditional-skipped",start+[row(direction,alt)],"REVIEW_INPUTS_COMPLETE",None),
            ("full-reviewed-inputs",start+[row(direction,choice),row(detail,questions[detail]["allowed_values"][0])],
              "REVIEW_INPUTS_COMPLETE",None),
        ]
        for label,evidence,status,question in cases:
            result=plan(name,evidence,registry=registry)
            if ((result["status"],result["next_question"])!=(status,question)
                    or result["recommended_action"] is not None
                    or result["production_release_allowed"]):
                raise AssertionError((name,label,result))
            if label=="conditional-skipped" and detail not in result["skipped_not_relevant"]:
                raise AssertionError((name,label,"missing recorded skip"))
            if label in {"foreign-scope-cannot-cover-gap","untrusted-observation"} and result[
                    "ignored_unscoped_or_untrusted_inputs"]!=1:
                raise AssertionError((name,label,"expected exactly one ignored input"))
            results.append({"archetype":name,"case":label,"status":status,"next_question":question})
    return {"profiles_version":version,"profile_file_sha256":digest,"passed":len(results),
            "scope":"SYNTHETIC_DEVELOPMENT_ONLY","production_release_allowed":False,"results":results}


if __name__=="__main__":
    print(json.dumps(run(),indent=2,sort_keys=True))
