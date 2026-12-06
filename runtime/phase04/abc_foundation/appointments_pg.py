"""Product appointment adapter for the existing frozen v1 Salon OS contract."""
from datetime import datetime, timezone
from hashlib import sha256
import re
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row

from .calendar_agenda import read_day
from .calendar_clients import history as client_history, search as client_search
from .calendar_choices import load as load_booking_choices
from .client_registration import register as register_client
from .oidc import Principal
from .pg_store import PostgresStore
from .store import DomainError, _nonempty

_IDEMPOTENCY = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})")
_CREATE = {"branch_id", "client_id", "specialist_id", "service_id", "start_at", "end_at"}
_DENIAL = {
    "invalid_appointment":400, "appointment_role_denied":403, "appointment_branch_not_ready":403,
    "appointment_client_unavailable":403, "appointment_service_unreleased":403,
    "appointment_staff_unavailable":409, "appointment_duration_invalid":400,
    "appointment_version_conflict":409, "appointment_capacity_conflict":409,
    "appointment_idempotency_conflict":409, "appointment_not_found":403,
}
_REQUIRED = _CREATE | {"appointment_id", "tenant_id", "state", "record_version", "timezone"}


def _key(value):
    if type(value) is not str or not _IDEMPOTENCY.fullmatch(value):
        raise DomainError(400,"invalid_idempotency_key")
    return value


def _id(value):
    if type(value) is not str or not _nonempty(value) or any(ord(ch)<32 or ord(ch)==127 for ch in value):
        raise DomainError(400,"invalid_appointment_identifier")
    return value


def _date(value):
    if type(value) is not str or not _TIMESTAMP.fullmatch(value):
        raise DomainError(400,"invalid_appointment_timestamp")
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise DomainError(400,"invalid_appointment_timestamp") from None


def _window(body):
    starts, ends = _date(body["start_at"]), _date(body["end_at"])
    if starts>=ends:
        raise DomainError(400,"invalid_appointment_window")
    return starts, ends


def _appointment_id(raw):
    try:
        target = UUID(raw)
        if len(raw)!=36 or str(target)!=raw:
            raise ValueError
        return target
    except (TypeError, ValueError, AttributeError):
        raise DomainError(403,"appointment_not_found") from None


class PostgresAppointments:
    """Dedicated non-elevated calendar connection, not the consultation DSN."""

    def __init__(self, dsn):
        self._database = PostgresStore(dsn)

    def _connect(self):
        return self._database._connect()

    @staticmethod
    def _bind(con, principal):
        if type(principal) is not Principal:
            raise DomainError(401,"verified_oidc_identity_required")
        issuer, subject = PostgresStore._principal(principal)
        role = con.execute("""SELECT pg_has_role(current_user,'abc_calendar_runtime','USAGE') AS allowed,
          pg_has_role(current_user,'abc_calendar_writer','MEMBER') AS writer,
          pg_has_role(current_user, to_regrole('abc_calendar_availability'), 'MEMBER') AS availability,
          pg_has_role(current_user, to_regrole('abc_calendar_registrar'), 'MEMBER') AS registrar, rolsuper OR rolbypassrls AS elevated
          FROM pg_catalog.pg_roles WHERE rolname=current_user""").fetchone()
        if not role or not role["allowed"] or role["writer"] or role["availability"] or role["registrar"] or role["elevated"]:
            raise DomainError(503,"invalid_calendar_database_role")
        PostgresStore._scope(con,issuer,subject)

    @staticmethod
    def _visible(con, target):
        row = con.execute("""SELECT tenant_id,branch_id,abc_calendar.appointment_json(a) AS response
          FROM abc_calendar.appointments a WHERE appointment_id=%s""",(target,)).fetchone()
        if not row:
            raise DomainError(403,"appointment_not_found")
        return row

    @staticmethod
    def _write(con, *args):
        try:
            row = con.execute("""SELECT abc_calendar.apply_appointment(
                %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) AS response""", args).fetchone()
        except psycopg.errors.ExclusionViolation:
            raise DomainError(409,"appointment_slot_conflict") from None
        except psycopg.errors.RaiseException as exc:
            code=exc.diag.message_primary
            if code not in _DENIAL:
                raise
            raise DomainError(_DENIAL[code],code) from None
        obj=row["response"] if row else None
        if type(obj) is not dict or set(obj)!=_REQUIRED or (obj["tenant_id"],obj["branch_id"])!=args[1:3]:
            raise DomainError(500,"appointment_receipt_postcondition")
        if args[0]=="RESCHEDULE" and obj["appointment_id"]!=str(args[3]):
            raise DomainError(500,"appointment_receipt_postcondition")
        return obj

    def create(self, principal, body, key):
        if type(body) is not dict or set(body)!=_CREATE:
            raise DomainError(400,"invalid_appointment_body")
        branch, client, specialist, service = (_id(body[k]) for k in
            ("branch_id","client_id","specialist_id","service_id"))
        starts, ends = _window(body)
        with self._connect() as con:
            self._bind(con,principal)
            scopes=con.execute("""SELECT DISTINCT tenant_id FROM abc.memberships WHERE branch_id=%s AND
              role IN ('SPECIALIST','RECEPTION','SALON_MANAGER')""",(branch,)).fetchall()
            if len(scopes)!=1:
                raise DomainError(403,"appointment_branch_denied")
            return self._write(con,"CREATE",scopes[0]["tenant_id"],branch,uuid4(),client,specialist,service,
                               starts,ends,None,None,_key(key))

    def get(self, principal, identifier):
        target = _appointment_id(identifier)
        with self._connect() as con:
            self._bind(con,principal)
            return self._visible(con,target)["response"]

    def register_client(self, principal, body, key):
        with self._connect() as con:
            con.execute("SET LOCAL statement_timeout = '5s'")
            self._bind(con,principal)
            return register_client(con,body,key)

    def client_projection(self, principal, body, *, history=False):
        with self._connect() as con:
            con.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            con.execute("SET LOCAL statement_timeout = '3s'")
            self._bind(con,principal)
            return (client_history if history else client_search)(con,body)

    def booking_choices(self, principal, branch, service, day):
        with self._connect() as con:
            con.execute("SET TRANSACTION READ ONLY")
            con.execute("SET LOCAL statement_timeout = '3s'")
            self._bind(con,principal)
            return load_booking_choices(con,branch,service,day)

    def agenda(self, principal, branch, day, after=None):
        with self._connect() as con:
            con.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            con.execute("SET LOCAL statement_timeout = '3s'")
            self._bind(con,principal)
            return read_day(con,branch,day,after)

    def reschedule(self, principal, identifier, body, key, expected):
        if type(body) is not dict or not {"start_at","end_at"}<=body.keys()<={"start_at","end_at","reason"}:
            raise DomainError(400,"invalid_appointment_body")
        if type(expected) is not int or not 0<=expected<=2147483647:
            raise DomainError(400,"expected_version_required")
        reason=body.get("reason")
        if "reason" in body and (type(reason) is not str or not reason or len(reason)>256):
            raise DomainError(400,"invalid_appointment_reason")
        reason_hash=sha256(reason.encode()).hexdigest() if reason else None
        starts, ends = _window(body)
        target = _appointment_id(identifier)
        with self._connect() as con:
            self._bind(con,principal)
            row=self._visible(con,target)
            return self._write(con,"RESCHEDULE",row["tenant_id"],row["branch_id"],target,None,None,None,
                               starts,ends,expected,reason_hash,_key(key))
