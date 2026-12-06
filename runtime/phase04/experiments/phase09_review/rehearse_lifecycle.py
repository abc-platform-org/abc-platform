"""Reproducible approve/reject/return and invalidation walkthrough."""
from dataclasses import replace
from datetime import date
import json

from experiments.phase05_profiles.build_pilot_preview import build_graph
from experiments.phase07_visual.fixture_intake import PURPOSES
from experiments.phase07_visual.visual_fixture_flow import VisualFixtureIntake
from experiments.phase08_history.selective_refinement import SelectiveHistory

from .bound_session_review import FixtureSessionReview
from .prerequisite_review import CAPABILITIES, FixturePrerequisiteReview
from .review_lifecycle import ReviewInputs, create_case_fixture

DATE = date(2026, 12, 6)
SCOPE = ("fixture:salon", "fixture:review-session")


def fixture(safety="CLEAR_FIXTURE"):
    lab = VisualFixtureIntake()
    generation = lab.grant(SCOPE, PURPOSES)
    original = lab.capture(SCOPE, generation, "visual")
    ticket = lab.begin(SCOPE, generation, original["original_id"])
    preview = lab.finish(SCOPE, generation, ticket)
    history = SelectiveHistory(lab, SCOPE, generation, preview["preview_id"])
    flow = FixtureSessionReview(history)
    answers = tuple(n["history"] for n in build_graph()["nodes"].values() if "review_receipt" in n)
    receipt = flow.record_consultation(answers[0])
    history.refine(history.checkpoint(), "left", "raise_red")
    cp = history.lock(history.checkpoint())
    handoff = flow.prepare(receipt, cp)
    inputs = ReviewInputs(handoff, "fixture:v1", CAPABILITIES, DATE, safety)
    return lab, generation, flow, cp, answers, inputs


def rehearsal():
    def new(safety):
        *_, flow, cp, answers, inputs = fixture(safety)
        case, author, reviewer = create_case_fixture(FixturePrerequisiteReview(flow))
        return flow, cp, answers, inputs, case, author, reviewer, case.submit(author, inputs)

    _, _, _, a, approved, _, a_reviewer, a_ticket = new("CLEAR_FIXTURE")
    first = approved.decide(a_reviewer, a_ticket, a, "APPROVE", "FIXTURE_CHECKS_MATCHED")
    amended_sop = replace(a, sop_version="fixture:v2", as_of=date(2026, 12, 8))
    superseded = approved.status(a_ticket, amended_sop)
    _, _, _, b, declined, _, b_reviewer, b_ticket = new("STOP_FIXTURE")
    rejected = declined.decide(b_reviewer, b_ticket, b, "REJECT", "FIXTURE_STOP_REQUIRED")
    flow, cp, answers, c, correction, c_author, c_reviewer, c_ticket = new("UNKNOWN_FIXTURE")
    returned = correction.decide(c_reviewer, c_ticket, c, "RETURN", "FIXTURE_CHANGES_NEEDED")
    receipt = flow.record_consultation(answers[1])
    updated = replace(c, prior_review=flow.prepare(receipt, cp), safety="CLEAR_FIXTURE")
    decision = correction.submit(c_author, updated)
    reviewed = correction.decide(c_reviewer, decision, updated, "APPROVE", "FIXTURE_CHECKS_MATCHED")
    return {"schema":"abc.phase09.fixture-review-rehearsal.v1", "cases":{
        "approved": first, "invalidated_by_sop_change": superseded, "rejected": rejected,
        "returned": returned, "resubmitted_and_reviewed": reviewed}}


if __name__ == "__main__":
    print(json.dumps(rehearsal(), indent=2, sort_keys=True))
