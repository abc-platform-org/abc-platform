"""Emit deterministic evidence from a new temporary fixture database."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import scheduling as s

DESK = "fixture:desk"
SCOPE = s.TEHRAN
FIRST = s.Slot("fixture:c1", "fixture:s1", "fixture:haircut", 540)


def rehearsal():
    with TemporaryDirectory() as d:
        db = Path(d) / "fixture.sqlite"
        lab = s.FixtureCalendar(db)
        original = lab.book(DESK, SCOPE, "fixture:book-first", FIRST)
        lab = s.FixtureCalendar(db)
        identical_retry = lab.book(DESK, SCOPE, "fixture:book-first", FIRST)
        rejected = {}
        for label, action in (
                ("other_salon", lambda:lab.calendar(DESK,s.OTHER)),
                ("unqualified", lambda:lab.book(DESK,SCOPE,"fixture:bad-worker",replace(FIRST,worker="fixture:trainee"))),
                ("overlap", lambda:lab.book(DESK,SCOPE,"fixture:overlap",
                                            replace(FIRST,client="fixture:c2",start_minute=555)))):
            try:
                action()
            except s.Denied as exc:
                rejected[label] = str(exc)
            else:
                raise RuntimeError("negative rehearsal did not reject")
        moved = lab.move(DESK,SCOPE,"fixture:move",original["appointment_id"],replace(FIRST,start_minute=570))
        cancelled = lab.cancel(DESK,SCOPE,"fixture:cancel",moved["appointment_id"])
        return {"schema":"abc.phase10.salon-rehearsal.v1", "scope":"SYNTHETIC_ONLY",
                "original":original, "identical_retry":identical_retry == original,
                "rejected":rejected, "rescheduled":moved, "cancelled":cancelled,
                "history":lab.client_history(DESK,SCOPE,FIRST.client),
                "final_calendar":lab.calendar(DESK,SCOPE), "live_booking":False}


if __name__ == "__main__":
    print(json.dumps(rehearsal(), sort_keys=True, indent=2))
