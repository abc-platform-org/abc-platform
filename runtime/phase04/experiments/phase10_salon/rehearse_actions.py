"""Reproduce one internal task and its reversal from a disposable database."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import scheduling as s
from .internal_action import FixtureActions


def rehearse():
    with TemporaryDirectory() as d:
        db = Path(d)/"fixture.sqlite"
        calendar = s.FixtureCalendar(db)
        actions = FixtureActions(calendar)
        branch, desk, manager = s.TEHRAN, "fixture:desk", "fixture:manager"
        slot = s.Slot("fixture:c1","fixture:s1","fixture:haircut",540)
        booking = calendar.book(desk,branch,"fixture:book",slot)
        proposal = actions.propose(desk,branch,booking["appointment_id"])
        ids = proposal["proposal"],proposal["proposal_sha256"]
        before = actions.active_task_count(manager,branch)
        approval = actions.decide(manager,branch,*ids,"fixture:decide",approve=True)
        after_approval = actions.active_task_count(manager,branch)
        task = actions.execute(manager,branch,*ids,"fixture:execute")
        actions = FixtureActions(s.FixtureCalendar(db))
        retry = actions.execute(manager,branch,*ids,"fixture:execute")
        active = actions.active_task_count(manager,branch)
        reversal = actions.reverse(manager,branch,*ids,"fixture:reverse")
        final = actions.active_task_count(manager,branch)
        return {"schema":"abc.phase10.internal-action-rehearsal.v1","scope":"SYNTHETIC_ONLY",
                "proposal":proposal,"approval":approval,"task":task,"reversal":reversal,
                "retry_equals_original":retry==task,"active_tasks":[before,after_approval,active,final],
                "appointment_preserved":calendar.calendar(desk,branch)==[booking],
                "external_effect":False}


if __name__ == "__main__":
    print(json.dumps(rehearse(), sort_keys=True, indent=2))
