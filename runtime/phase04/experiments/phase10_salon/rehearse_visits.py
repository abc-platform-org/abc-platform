"""Reproduce the Tehran fixture journey from booking to reversed invoice."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import scheduling as s
from .visits import FixtureVisits


def rehearse():
    with TemporaryDirectory() as d:
        db = Path(d) / "fixture.sqlite"
        cal = s.FixtureCalendar(db)
        flow = FixtureVisits(cal)
        branch = s.TEHRAN
        cashier = "fixture:cashier"
        booking = cal.book("fixture:desk", branch, "fixture:book",
                           s.Slot("fixture:c1", "fixture:s1", "fixture:haircut", 540))
        completion = flow.complete("fixture:s1", branch, "fixture:complete",
                                   booking["appointment_id"], booking["receipt_sha256"], minute=570)
        quantities = {"fixture:haircut": 1, "fixture:wax": 2}
        quote = flow.quote(cashier, branch, quantities)
        args = (cashier, branch, "fixture:invoice", booking["appointment_id"],
                completion["receipt_sha256"], quantities, quote["quote_sha256"])
        before = flow.report(cashier, branch)
        completed = flow.invoice(*args)
        flow = FixtureVisits(s.FixtureCalendar(db))
        retry = flow.invoice(*args)
        after = flow.report(cashier, branch)
        reversal = flow.reverse("fixture:manager", branch, "fixture:reverse",
                                completed["invoice"]["receipt_sha256"])
        return {
            "schema": "abc.phase10.visit-invoice-rehearsal.v1", "scope": "SYNTHETIC_ONLY",
            "booking_sha256": booking["receipt_sha256"], "completion": completion,
            "posted": completed, "retry_matches": retry == completed, "reversal": reversal,
            "before_invoice": before, "after_invoice": after,
            "after_reversal": flow.report(cashier, branch),
            "appointment_preserved": cal.calendar("fixture:desk", branch) == [booking],
            "external_effect": False,
        }


if __name__ == "__main__":
    print(json.dumps(rehearse(), sort_keys=True, indent=2))
