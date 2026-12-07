"""Minimal read projections for reception; not a consent issuer or dispatch route."""
from datetime import datetime, timezone
import re
import unicodedata
from uuid import UUID

from .store import DomainError, _nonempty

SEARCH = "/_calendar/v1/client-search"
HISTORY = "/_calendar/v1/client-history"
CHECK = "/_calendar/v1/consent-check"
_PURPOSES = {"CAPTURE","AI_PROCESSING","PREVIEW_STORAGE","MARKETING"}
_CURSOR = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z")
_PAGE = 25


def _valid(value):
    return _nonempty(value) and not any(unicodedata.category(c) in {"Cc","Cs"} for c in value)


def _scope(con, branch):
    # Include specialist memberships in ambiguity detection: the frozen booking
    # API also refuses ambiguous branch references across eligible roles.
    rows=con.execute("""SELECT tenant_id,bool_or(role IN ('RECEPTION','SALON_MANAGER')) AS desk
        FROM abc.memberships WHERE branch_id=%s AND role IN ('RECEPTION','SALON_MANAGER','SPECIALIST')
        GROUP BY tenant_id LIMIT 2""",(branch,)).fetchall()
    if len(rows)!=1 or not rows[0]["desk"]:
        raise DomainError(403,"calendar_client_denied")
    return rows[0]["tenant_id"]


def _strict(body, required, optional=()):
    if not set(required)<=body.keys()<=set(required)|set(optional):
        raise DomainError(400,"calendar_client_invalid")
    if any(not _valid(v) for v in body.values()):
        raise DomainError(400,"calendar_client_invalid")


def _utc(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")


def search(con, body):
    _strict(body,("branch_id","query"))
    term=body["query"]
    if not 2<=len(term)<=80:
        raise DomainError(400,"calendar_client_invalid")
    branch=body["branch_id"]
    tenant=_scope(con,branch)
    # Match literal substrings only: no wildcard expansion or empty enumeration.
    rows=con.execute("""SELECT d.client_id,d.display_name FROM abc_calendar.client_directory d
      JOIN abc_calendar.admitted_clients a USING(tenant_id,branch_id,client_id)
      WHERE d.tenant_id=%s AND d.branch_id=%s AND a.active
        AND strpos(lower(d.display_name),lower(%s))>0
      ORDER BY lower(d.display_name),d.client_id LIMIT 13""",(tenant,branch,term)).fetchall()
    return {"items":rows[:12],"refine":len(rows)>12}


def history(con, body):
    _strict(body,("branch_id","client_id"),("after",))
    branch,client=(body[k] for k in ("branch_id","client_id"))
    tenant=_scope(con,branch)
    stamp=mark=None
    if "after" in body:
        try:
            raw,identifier=body["after"].split("~")
            mark=UUID(identifier)
            if str(mark)!=identifier or not _CURSOR.fullmatch(raw):
                raise ValueError
            stamp=datetime.fromisoformat(raw)
        except ValueError:
            raise DomainError(400,"calendar_client_invalid") from None
    profile=con.execute("""SELECT d.client_id,d.display_name FROM abc_calendar.client_directory d
      JOIN abc_calendar.admitted_clients a USING(tenant_id,branch_id,client_id)
      WHERE d.tenant_id=%s AND d.branch_id=%s AND d.client_id=%s AND a.active""",
      (tenant,branch,client)).fetchone()
    if not profile:
        raise DomainError(403,"calendar_client_denied")
    rows=con.execute("""SELECT appointment_id,service_id,start_at,end_at,timezone,state
      FROM abc_calendar.appointments WHERE tenant_id=%s AND branch_id=%s AND client_id=%s
        AND (%s::timestamptz IS NULL OR (start_at,appointment_id)<(%s::timestamptz,%s::uuid))
      ORDER BY start_at DESC,appointment_id DESC LIMIT %s""",(tenant,branch,client,stamp,stamp,mark,_PAGE+1)).fetchall()
    items=[{**r,"appointment_id":str(r["appointment_id"]),"start_at":_utc(r["start_at"]),
            "end_at":_utc(r["end_at"])} for r in rows[:_PAGE]]
    next_cursor=items[-1]["start_at"]+"~"+items[-1]["appointment_id"] if len(rows)>_PAGE else None
    return {"client":profile,"items":items,"next":next_cursor}


def check(store, actor, body, *, synthetic_preview=False):
    """Use the existing session evidence; never grant capture, AI or message execution."""
    _strict(body,("purpose",),("session_id",))
    purpose=body["purpose"]
    if purpose not in _PURPOSES:
        raise DomainError(400,"calendar_client_invalid")
    if purpose=="MARKETING":
        # Salon marketing opt-in has no production authority yet. Consultation
        # consent cannot be re-purposed for outreach.
        raise DomainError(403,"marketing_opt_in_unavailable")
    if "session_id" not in body:
        raise DomainError(400,"calendar_client_invalid")
    options={"synthetic_preview":True} if synthetic_preview else {}
    if not store.has_verified_consent(actor,body["session_id"],purpose,**options):
        raise DomainError(403,"verified_purpose_consent_required")
    return {"purpose":purpose,"evidence_verified":True,"execution_authorized":False}
