"""Compute one source-linked fixture metric for ENG-18; never infer financial data."""
from datetime import timedelta

from .scheduling import DAY, Denied, FixtureCalendar, digest

DEFINITION = "fixture.appointments.active-starts.v1"


def booking_insight(calendar, actor, branch, begin, end):
    if type(calendar) is not FixtureCalendar:
        raise Denied("FIXTURE_CALENDAR_REQUIRED")
    if (type(begin) is not int or type(end) is not int
            or not 0 <= begin < end <= 1440 or begin % 15 or end % 15):
        raise Denied("FIXTURE_WINDOW_INVALID")
    start = DAY + timedelta(minutes=begin)
    stop = DAY + timedelta(minutes=end)
    seen, fingerprints = set(), []
    for row in calendar.calendar(actor, branch):
        check = {k:v for k,v in row.items() if k != "receipt_sha256"}
        if (row["receipt_sha256"] != digest(check)
                or (row["tenant_id"], row["branch_id"]) != branch
                or row["scope"] != "SYNTHETIC_ONLY" or row["live_booking"] is not False
                or row["state"] != "FIXTURE_CONFIRMED" or row["operation"] not in {"BOOK", "MOVE"}
                or row["appointment_id"] in seen):
            raise Denied("FIXTURE_METRIC_SOURCE_INVALID")
        seen.add(row["appointment_id"])
        if start.isoformat() <= row["start_at"] < stop.isoformat():
            fingerprints.append(row["receipt_sha256"])
    return {
        "scope":"SYNTHETIC_ONLY", "definition":DEFINITION,
        "tenant":branch[0], "branch":branch[1],
        "window_start_inclusive":start.isoformat(), "window_end_exclusive":stop.isoformat(),
        "timezone":"Asia/Tehran",
        "source":"FixtureCalendar.calendar: committed BOOK/MOVE receipt for current, consent-visible appointment",
        "formula":"Count distinct active appointments whose scheduled starts lie within the window",
        "unit":"appointment", "currency":None, "denominator":None,
        "value":len(fingerprints), "source_receipt_sha256":sorted(fingerprints),
        "revenue":{"status":"UNAVAILABLE_NO_FINANCIAL_SOURCE","amount":None,"currency":None},
        "live":False, "execution_authorized":False,
    }
