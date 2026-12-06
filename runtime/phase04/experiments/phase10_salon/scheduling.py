"""Persisted fixture-only appointments; no network, payment, or live customers."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from zoneinfo import ZoneInfo

SPEC = Path(__file__).with_name("fixtures.sql")
DAY = datetime(2026, 12, 7, tzinfo=ZoneInfo("Asia/Tehran"))
TEHRAN = ("fixture:tehran", "fixture:central")
OTHER = ("fixture:other", "fixture:east")
NORTH = (TEHRAN[0], "fixture:north")
ACTORS = {
    "fixture:desk": (TEHRAN, True),
    "fixture:observer": (TEHRAN, False),
    "fixture:north-desk": (NORTH, True),
    "fixture:other-desk": (OTHER, True),
}
REQUEST = re.compile(r"fixture:[a-z0-9-]{1,40}\Z")


class Denied(ValueError):
    """Local diagnostic code."""


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(obj):
    return sha256(encode(obj).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Slot:
    client: str
    worker: str
    service: str
    start_minute: int


class FixtureCalendar:
    def __init__(self, db_path):
        self._path = db_path
        with self._connect() as con:
            con.executescript(SPEC.read_text(encoding="utf-8"))

    @contextmanager
    def _connect(self):
        con = sqlite3.connect(self._path, isolation_level=None, timeout=5)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA foreign_keys=ON")
            yield con
        finally:
            con.close()

    @staticmethod
    def _actor(actor, branch, *, writes=False):
        if type(actor) is not str or actor not in ACTORS or ACTORS[actor][0] != branch:
            raise Denied("SALON_SCOPE_DENIED")
        if writes and not ACTORS[actor][1]:
            raise Denied("BOOKING_ROLE_REQUIRED")

    @staticmethod
    def _consent(con, branch, client):
        row = con.execute("SELECT consent,consent_revision FROM clients WHERE tenant=? AND branch=? AND client=?",
                          (*branch, client)).fetchone()
        if not row or row["consent"] != 1:
            raise Denied("CUSTOMER_OR_CONSENT_UNAVAILABLE")
        return row["consent_revision"]

    def book(self, actor, branch, request, slot):
        return self._command(actor, branch, request, "BOOK", slot)

    def move(self, actor, branch, request, appointment, slot):
        return self._command(actor, branch, request, "MOVE", slot, appointment)

    def cancel(self, actor, branch, request, appointment):
        return self._command(actor, branch, request, "CANCEL", target=appointment)

    def _command(self, actor, branch, request, operation, slot=None, target=None):
        self._actor(actor, branch, writes=True)
        if type(request) is not str or not REQUEST.fullmatch(request):
            raise Denied("FIXTURE_REQUEST_REQUIRED")
        if operation != "CANCEL" and (type(slot) is not Slot or type(slot.start_minute) is not int
                or slot.start_minute < 0 or slot.start_minute >= 1440 or slot.start_minute % 15
                or any(type(v) is not str or not REQUEST.fullmatch(v)
                       for v in (slot.client, slot.worker, slot.service))):
            raise Denied("INVALID_FIXTURE_SLOT")
        if operation != "BOOK" and (type(target) is not str or not target.startswith("fx-appt-")):
            raise Denied("FIXTURE_APPOINTMENT_REQUIRED")
        fingerprint = digest({"operation": operation, "target": target,
                              "slot": asdict(slot) if slot is not None else None})
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                from .branch_policy import permitted
                permitted(con, actor, branch, write=True)
                existing = con.execute(
                    "SELECT * FROM receipts WHERE tenant=? AND branch=? AND actor=? AND request=?",
                    (*branch, actor, request)).fetchone()
                if existing:
                    if existing["command_hash"] != fingerprint:
                        raise Denied("IDEMPOTENCY_CONFLICT")
                    receipt = json.loads(existing["payload"])
                    self._consent(con, branch, receipt["client_id"])
                    state = con.execute(
                        "SELECT state FROM appointments WHERE id=? AND tenant=? AND branch=?",
                        (existing["appointment"], *branch)).fetchone()
                    if not state or state["state"] != receipt["state"]:
                        raise Denied("APPOINTMENT_CHANGED_SINCE_RECEIPT")
                else:
                    receipt = self._apply(con, actor, branch, request, operation, slot, target, fingerprint)
                con.commit()
            except sqlite3.IntegrityError as exc:
                con.rollback()
                if str(exc) == "FIXTURE_VISIT_ALREADY_INVOICED":
                    raise Denied(str(exc)) from exc
                raise
            except BaseException:
                con.rollback()
                raise
        return receipt

    def _apply(self, con, actor, branch, request, operation, slot, target, fingerprint):
        old = None
        if target is not None:
            old = con.execute(
                "SELECT * FROM appointments WHERE id=? AND tenant=? AND branch=? "
                "AND state='FIXTURE_CONFIRMED'", (target, *branch)).fetchone()
            if old is None:
                raise Denied("CURRENT_APPOINTMENT_UNAVAILABLE")
        if operation == "CANCEL":
            client, worker, service, start, end = (old[k] for k in ("client","worker","service","starts","ends"))
            consent = self._consent(con, branch, client)
            appt, state = target, "FIXTURE_CANCELLED"
            con.execute("UPDATE appointments SET state=? WHERE id=?", (state, target))
        else:
            client, worker, service, start = slot.client, slot.worker, slot.service, slot.start_minute
            if old is not None and (old["client"], old["service"]) != (client, service):
                raise Denied("MOVE_CANNOT_CHANGE_CLIENT_OR_SERVICE")
            consent = self._consent(con, branch, client)
            end = self._check_slot(con, branch, slot, target)
            if old is not None:
                con.execute("UPDATE appointments SET state='FIXTURE_CANCELLED' WHERE id=?", (target,))
            appt = "fx-appt-" + digest([*branch, actor, request])[:32]
            state = "FIXTURE_CONFIRMED"
            con.execute("INSERT INTO appointments VALUES (?,?,?,?,?,?,?,?,?)",
                        (appt, *branch, client, worker, service, start, end, state))
        data = {
            "scope":"SYNTHETIC_ONLY", "operation":operation, "appointment_id":appt,
            "tenant_id":branch[0], "branch_id":branch[1], "client_id":client,
            "specialist_id":worker, "service_id":service, "timezone":"Asia/Tehran",
            "start_at":(DAY + timedelta(minutes=start)).isoformat(),
            "end_at":(DAY + timedelta(minutes=end)).isoformat(),
            "state":state, "consent_revision":consent, "replaces":target if operation=="MOVE" else None,
            "request_fingerprint":fingerprint, "live_booking":False, "execution_authorized":False,
        }
        receipt = data | {"receipt_sha256":digest(data)}
        con.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?,?,?)",
                    (*branch, actor, request, fingerprint, appt, operation, encode(receipt)))
        return receipt

    @staticmethod
    def _check_slot(con, branch, slot, excluded):
        from .branch_policy import allowed_slot
        starts = slot.start_minute
        service = con.execute("SELECT minutes FROM services WHERE tenant=? AND branch=? AND service=?",
                              (*branch, slot.service)).fetchone()
        if not service:
            raise Denied("SERVICE_UNAVAILABLE")
        ends = starts + service["minutes"]
        staff = con.execute("SELECT * FROM staff WHERE tenant=? AND branch=? AND worker=? AND service=?",
                            (*branch, slot.worker, slot.service)).fetchone()
        if not staff or staff["qualified"] != 1:
            raise Denied("SPECIALIST_NOT_QUALIFIED")
        effective = allowed_slot(con, branch, slot.worker, slot.service, staff)
        if not effective[0] <= starts < ends <= effective[1]:
            raise Denied("OUTSIDE_AVAILABLE_SHIFT")
        booked = con.execute(
            "SELECT * FROM appointments WHERE tenant=? AND branch=? "
            "AND state='FIXTURE_CONFIRMED' AND starts<? AND ends>? AND id IS NOT ?",
            (*branch, ends, starts, excluded)).fetchall()
        if any(r["worker"] == slot.worker for r in booked):
            raise Denied("SPECIALIST_TIME_CONFLICT")
        if any(r["client"] == slot.client for r in booked):
            raise Denied("CLIENT_TIME_CONFLICT")
        capacity = con.execute("SELECT capacity FROM salons WHERE tenant=? AND branch=?", branch).fetchone()[0]
        if any(sum(r["starts"] <= minute < r["ends"] for r in booked) >= capacity
               for minute in range(starts, ends, 15)):
            raise Denied("SALON_CAPACITY_FULL")
        return ends

    def withdraw_consent(self, actor, branch, client):
        self._actor(actor, branch, writes=True)
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            from .branch_policy import permitted
            permitted(con, actor, branch, write=True)
            prior = self._consent(con, branch, client)
            con.execute(
                "UPDATE clients SET consent=0, consent_revision=? WHERE tenant=? AND branch=? AND client=?",
                (prior+1, *branch, client))
            con.commit()
        return prior+1

    def client_history(self, actor, branch, client):
        self._actor(actor, branch)
        with self._connect() as con:
            con.execute("BEGIN")
            from .branch_policy import permitted
            permitted(con, actor, branch)
            self._consent(con, branch, client)
            rows = con.execute(
                "SELECT r.payload FROM receipts r JOIN appointments a ON (a.id,a.tenant,a.branch)=(r.appointment,r.tenant,r.branch) "
                "WHERE r.tenant=? AND r.branch=? AND a.client=? ORDER BY r.rowid",
                (*branch, client)).fetchall()
            return [json.loads(row["payload"]) for row in rows]

    def calendar(self, actor, branch):
        self._actor(actor, branch)
        with self._connect() as con:
            con.execute("BEGIN")
            from .branch_policy import permitted
            permitted(con, actor, branch)
            rows = con.execute(
                "SELECT r.payload FROM receipts r JOIN appointments a ON (a.id,a.tenant,a.branch)=(r.appointment,r.tenant,r.branch) "
                "JOIN clients c ON (c.tenant,c.branch,c.client)=(a.tenant,a.branch,a.client) "
                "WHERE r.tenant=? AND r.branch=? AND r.operation IN ('BOOK','MOVE') "
                "AND a.state='FIXTURE_CONFIRMED' AND c.consent=1 ORDER BY a.starts,a.id", branch).fetchall()
            return [json.loads(row["payload"]) for row in rows]
