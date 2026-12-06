"""Strict workspace transport for the proposed read-only booking choices."""
from datetime import date
import re
from urllib.parse import parse_qs


from .store import DomainError, _nonempty

PATH = "/_calendar/v1/booking-choices"
_KEYS = (set(), {"branch"}, {"branch","service","day"})
_DATE = re.compile(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}")
_DENIED = {"calendar_choices_invalid":400, "calendar_choices_denied":403, "calendar_choices_limit":422}


def parse(query):
    try:
        if len(query)>1500:
            raise ValueError
        q=parse_qs(query,strict_parsing=True,keep_blank_values=True,encoding="utf-8",
                   errors="strict",max_num_fields=3)
        if set(q) not in _KEYS or any(len(v)!=1 for v in q.values()):
            raise ValueError
        branch=q.get("branch",[None])[0]
        service=q.get("service",[None])[0]
        day=q.get("day",[None])[0]
        for name in ("branch","service"):
            if name in q and (not _nonempty(q[name][0]) or any(ord(c)<32 or ord(c)==127 for c in q[name][0])):
                raise ValueError
        if day is not None:
            if not _DATE.fullmatch(day):
                raise ValueError
            day=date.fromisoformat(day)
        return branch,service,day
    except ValueError:
        raise DomainError(400,"calendar_choices_invalid") from None


def load(con, branch, service, day):
    from psycopg.errors import RaiseException

    try:
        result=con.execute("SELECT abc_calendar.booking_choices(%s,%s,%s) AS choices",
                           (branch,service,day)).fetchone()["choices"]
    except RaiseException as exc:
        error=exc.diag.message_primary
        if error in _DENIED:
            raise DomainError(_DENIED[error],error) from None
        raise
    return result
