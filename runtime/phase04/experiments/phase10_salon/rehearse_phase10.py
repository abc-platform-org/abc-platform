"""End-to-end synthetic evidence for the Phase 10 engineering/acceptance distinction."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import scheduling as s
from .branch_policy import FixtureBranch
from .business_pulse import business_pulse, recommend_stock
from .engagement import FixtureEngagement
from .internal_action import FixtureActions
from .visits import FixtureVisits


def rehearse():
    with TemporaryDirectory() as directory:
        db = Path(directory) / "phase10.sqlite"
        cal = s.FixtureCalendar(db)
        config, actions, engagement, visits = (FixtureBranch(cal), FixtureActions(cal),
                                               FixtureEngagement(cal), FixtureVisits(cal))
        branch = s.TEHRAN
        desk, manager, cashier = "fixture:desk", "fixture:manager", "fixture:cashier"
        receipt = cal.book(desk, branch, "fixture:book",
                           s.Slot("fixture:c1", "fixture:s1", "fixture:haircut", 540))
        visit = receipt["appointment_id"]
        source = receipt["receipt_sha256"]
        completion = visits.complete("fixture:s1", branch, "fixture:attest", visit, source, minute=570)
        items = {"fixture:haircut": 1, "fixture:wax": 4}
        quote = visits.quote(cashier, branch, items)
        bill = visits.invoice(cashier, branch, "fixture:invoice", visit, completion["receipt_sha256"],
                              items, quote["quote_sha256"])
        engagement.feedback("fixture:c1", branch, "fixture:feedback", visit, score=5)
        engagement.choose_marketing("fixture:c1", branch, "fixture:opt-in", allowed=True)
        review = engagement.prepare_rebook(manager, branch, "fixture:rebook", visit, confirm=True)
        proposal = actions.propose(desk, branch, visit)
        proposal_ids = proposal["proposal"], proposal["proposal_sha256"]
        approval = actions.decide(manager, branch, *proposal_ids, "fixture:approve", approve=True)
        task = actions.execute(manager, branch, *proposal_ids, "fixture:apply")
        report = business_pulse(cal, manager, desk, branch, 540, 600)
        advice = recommend_stock(cal, manager, branch)
        engagement.choose_marketing("fixture:c1", branch, "fixture:opt-out", allowed=False)
        prior_policy = config.set_shift("fixture:central-admin", branch, "fixture:shift", 0,
                                        "fixture:s1", "fixture:haircut", 600, 660)
        closed_policy = config.change_access("fixture:central-admin", branch, "fixture:access", 1,
                                             cashier, "SUSPENDED")
        try:
            visits.quote(cashier, branch, items)
        except s.Denied as exc:
            restriction = str(exc)
        else:
            raise RuntimeError("test cashier was not suspended")
        visits.reverse(manager, branch, "fixture:reverse", bill["invoice"]["receipt_sha256"])
        after = business_pulse(s.FixtureCalendar(db), manager, desk, branch, 540, 600)
        return {
            "definition": "abc.phase10.salon-operations-rehearsal.v1", "scope": "SYNTHETIC_ONLY",
            "booking_sha256": source, "visit_link": bill["link"], "before_reversal": report,
            "stock_recommendation": advice, "rebook_internal_only": review["detail"]["status"],
            "approval_sha256": approval["receipt_sha256"], "task_sha256": task["receipt_sha256"],
            "branch_policy": [prior_policy, closed_policy], "cashier_check": restriction,
            "after_opt_out_and_reversal": after,
            "other_tenant_notices": engagement.inbox("fixture:other-manager", s.OTHER)["items"],
            "external_effect": False,
        }


if __name__ == "__main__":
    print(json.dumps(rehearse(), sort_keys=True, indent=2))
