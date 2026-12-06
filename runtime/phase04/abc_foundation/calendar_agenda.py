"""Read-only candidate branch agenda. No writes or customer projections."""
from datetime import date, datetime, time, timedelta, timezone
import re
from urllib.parse import parse_qs
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .store import DomainError, _nonempty

PATH = "/_calendar/v1/agenda"
PAGE_SIZE = 40
_DAY = re.compile(r"(?:20[0-9]{2})-[0-9]{2}-[0-9]{2}")
_CURSOR_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z")
_RANGE = timedelta(days=1)


def _invalid():
    return DomainError(400, "calendar_agenda_invalid")


def _utc(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")


def query_params(query):
    try:
        if len(query)>1024:
            raise ValueError
        pairs=parse_qs(query,keep_blank_values=True,strict_parsing=True,encoding="utf-8",
                       errors="strict",max_num_fields=3)
        if not {"branch","day"} <= pairs.keys() <= {"branch","day","after"} or any(len(v)!=1 for v in pairs.values()):
            raise ValueError
        return {k:v[0] for k,v in pairs.items()}
    except ValueError:
        raise _invalid() from None


def _inputs(branch, day, after):
    try:
        if not _nonempty(branch) or any(ord(c)<32 or ord(c)==127 for c in branch):
            raise ValueError
        if not isinstance(day,str) or not _DAY.fullmatch(day):
            raise ValueError
        day=date.fromisoformat(day)
        marker_time=marker_id=None
        if after is not None:
            if not isinstance(after,str) or len(after)!=64:
                raise ValueError
            stamp,raw=after.split("~")
            marker_id=UUID(raw)
            if str(marker_id)!=raw or not _CURSOR_TIME.fullmatch(stamp):
                raise ValueError
            marker_time=datetime.fromisoformat(stamp)
        return day,marker_time,marker_id
    except ValueError:
        raise _invalid() from None


def read_day(con, branch, day, after=None):
    """Run only inside the verified-principal read transaction (RLS is mandatory)."""
    day,marker_time,marker_id=_inputs(branch,day,after)
    scopes=con.execute("""
        SELECT DISTINCT m.tenant_id,c.timezone
        FROM abc.memberships m
        LEFT JOIN abc_calendar.branch_config c ON c.tenant_id=m.tenant_id AND c.branch_id=m.branch_id
        WHERE m.branch_id=%s AND m.role IN ('SALON_MANAGER','RECEPTION','SPECIALIST')
        LIMIT 2
    """,(branch,)).fetchall()
    if len(scopes)!=1 or not scopes[0]["timezone"]:
        raise DomainError(403,"calendar_agenda_denied")
    tenant,tz=scopes[0]["tenant_id"],scopes[0]["timezone"]
    try:
        zone=ZoneInfo(tz)
        starts=datetime.combine(day,time.min,zone).astimezone(timezone.utc)
        ends=datetime.combine(day+_RANGE,time.min,zone).astimezone(timezone.utc)
        if ends<=starts:
            raise ValueError
    except (ZoneInfoNotFoundError,ValueError):
        raise DomainError(403,"calendar_agenda_denied") from None
    rows=con.execute("""
        SELECT a.appointment_id,a.service_id,a.start_at,a.end_at,a.state
        FROM abc_calendar.appointments a
        WHERE a.tenant_id=%s AND a.branch_id=%s AND a.end_at>%s AND a.start_at<%s
          AND (%s::timestamptz IS NULL OR (a.start_at,a.appointment_id)>(%s::timestamptz,%s::uuid))
        ORDER BY a.start_at,a.appointment_id LIMIT %s
    """,(tenant,branch,starts,ends,marker_time,marker_time,marker_id,PAGE_SIZE+1)).fetchall()
    items=[{"appointment_id":str(r["appointment_id"]),"service_id":r["service_id"],
            "start_at":_utc(r["start_at"]),"end_at":_utc(r["end_at"]),"state":r["state"]} for r in rows[:PAGE_SIZE]]
    cursor=None
    if len(rows)>PAGE_SIZE:
        cursor=items[-1]["start_at"]+"~"+items[-1]["appointment_id"]
    return {"branch_id":branch,"day":day.isoformat(),"timezone":tz,"items":items,"next":cursor}
