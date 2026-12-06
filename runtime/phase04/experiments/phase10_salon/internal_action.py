"""Rehearsal of proposal, explicit manager approval, and one internal task receipt."""
from contextlib import contextmanager
import json
from pathlib import Path
import re

from . import scheduling as s
from .branch_policy import permitted

POLICY = "fixture:internal-followup-v1"
KIND = "FIXTURE_INTERNAL_FOLLOW_UP"
SCHEMA = Path(__file__).with_name("actions.sql")
MANAGERS = {"fixture:manager": s.TEHRAN, "fixture:other-manager": s.OTHER}
APPOINTMENT = re.compile(r"fx-appt-[a-f0-9]{32}\Z")


class FixtureActions:
    def __init__(self, calendar):
        if type(calendar) is not s.FixtureCalendar:
            raise s.Denied("FIXTURE_CALENDAR_REQUIRED")
        self._calendar = calendar
        with calendar._connect() as con:
            con.executescript(SCHEMA.read_text(encoding="utf-8"))

    @contextmanager
    def _write(self, actor, branch):
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                permitted(con, actor, branch, write=True)
                yield con
                con.commit()
            except BaseException:
                con.rollback()
                raise

    @staticmethod
    def _manager(actor, branch):
        if type(actor) is not str or actor not in MANAGERS or MANAGERS[actor] != branch:
            raise s.Denied("SCOPED_MANAGER_REQUIRED")

    @staticmethod
    def _command(command):
        if type(command) is not str or not s.REQUEST.fullmatch(command):
            raise s.Denied("FIXTURE_COMMAND_REQUIRED")

    @staticmethod
    def _source(con, branch, appointment):
        row = con.execute(
            "SELECT r.payload,c.consent_revision,c.consent FROM appointments a "
            "JOIN receipts r ON (r.appointment,r.tenant,r.branch)=(a.id,a.tenant,a.branch) "
            "JOIN clients c ON (c.tenant,c.branch,c.client)=(a.tenant,a.branch,a.client) "
            "WHERE a.id=? AND a.tenant=? AND a.branch=? AND a.state='FIXTURE_CONFIRMED' "
            "AND r.operation IN ('BOOK','MOVE')", (appointment,*branch)).fetchone()
        if row is None or row["consent"] != 1:
            raise s.Denied("APPOINTMENT_OR_CONSENT_STALE")
        doc = json.loads(row["payload"])
        sha = doc.get("receipt_sha256")
        if (sha != s.digest({k:v for k,v in doc.items() if k!="receipt_sha256"})
                or doc["appointment_id"] != appointment
                or (doc["tenant_id"],doc["branch_id"]) != branch
                or doc["consent_revision"] != row["consent_revision"]
                or doc["scope"] != "SYNTHETIC_ONLY" or doc["state"] != "FIXTURE_CONFIRMED"
                or doc["live_booking"] is not False):
            raise s.Denied("SOURCE_RECEIPT_MISMATCH")
        return sha

    def propose(self, actor, branch, appointment, *, kind=KIND):
        self._calendar._actor(actor, branch, writes=True)
        if kind != KIND:
            raise s.Denied("ONLY_INTERNAL_FIXTURE_ACTION")
        if type(appointment) is not str or not APPOINTMENT.fullmatch(appointment):
            raise s.Denied("FIXTURE_APPOINTMENT_REQUIRED")
        with self._write(actor, branch) as con:
            source = self._source(con, branch, appointment)
            key = "fx-proposal-" + s.digest([*branch,appointment,POLICY])[:32]
            data = {"proposal":key,"scope":"SYNTHETIC_ONLY","branch":list(branch),
                    "source_appointment":appointment,"source_receipt_sha256":source,
                    "policy":POLICY,"kind":KIND}
            sha = s.digest(data)
            con.execute("INSERT OR IGNORE INTO fixture_proposals VALUES (?,?,?,?,?,?,?,'PROPOSED')",
                        (key,*branch,appointment,POLICY,source,sha))
            row = self._proposal(con, branch, key, sha)
            return data | {"proposal_sha256":sha,"state":row["state"],"external_effect":False}

    @staticmethod
    def _proposal(con, branch, key, expected):
        if type(key) is not str or type(expected) is not str:
            raise s.Denied("STALE_OR_OUT_OF_SCOPE_PROPOSAL")
        row = con.execute("SELECT * FROM fixture_proposals WHERE id=? AND tenant=? AND branch=?",
                          (key,*branch)).fetchone()
        if row is None or row["proposal_sha"] != expected or row["policy"] != POLICY:
            raise s.Denied("STALE_OR_OUT_OF_SCOPE_PROPOSAL")
        return row

    @staticmethod
    def _prior(con, actor, branch, command, key, step):
        row = con.execute(
            "SELECT * FROM fixture_action_log WHERE tenant=? AND branch=? AND actor=? AND command=?",
            (*branch,actor,command)).fetchone()
        if row:
            if row["proposal"] != key or row["step"] != step:
                raise s.Denied("ACTION_IDEMPOTENCY_CONFLICT")
            doc = json.loads(row["payload"])
            if doc["receipt_sha256"] != s.digest({k:v for k,v in doc.items() if k!="receipt_sha256"}):
                raise s.Denied("ACTION_RECEIPT_MISMATCH")
            return doc
        return None

    @staticmethod
    def _save(con, actor, branch, row, step, command, *, approval=None):
        data = {"scope":"SYNTHETIC_ONLY","proposal":row["id"],"branch":list(branch),
                "proposal_sha256":row["proposal_sha"],"source_receipt_sha256":row["source_sha"],
                "actor":actor,"command":command,"step":step,"approval_receipt_sha256":approval,
                "external_effect":False,"live_execution_authorized":False}
        record = data | {"receipt_sha256":s.digest(data)}
        con.execute("INSERT INTO fixture_action_log VALUES (?,?,?,?,?,?,?)",
                    (row["id"],step,*branch,actor,command,s.encode(record)))
        return record

    def decide(self, actor, branch, key, expected_sha, command, *, approve):
        self._manager(actor, branch)
        self._command(command)
        if type(approve) is not bool:
            raise s.Denied("EXPLICIT_DECISION_REQUIRED")
        step = "APPROVED" if approve else "REJECTED"
        with self._write(actor, branch) as con:
            row = self._proposal(con, branch, key, expected_sha)
            prior = self._prior(con, actor, branch, command, key, step)
            if self._source(con, branch, row["appointment"]) != row["source_sha"]:
                raise s.Denied("SOURCE_RECEIPT_MISMATCH")
            if prior is not None:
                return prior
            if row["state"] != "PROPOSED":
                raise s.Denied("PROPOSAL_NOT_DECIDABLE")
            con.execute("UPDATE fixture_proposals SET state=? WHERE id=?", (step,key))
            return self._save(con, actor, branch, row, step, command)

    def execute(self, actor, branch, key, expected_sha, command):
        self._manager(actor, branch)
        self._command(command)
        with self._write(actor, branch) as con:
            row = self._proposal(con, branch, key, expected_sha)
            prior = self._prior(con, actor, branch, command, key, "DONE")
            if prior is not None and row["state"] == "REVERSED":
                raise s.Denied("TASK_NO_LONGER_ACTIVE")
            if self._source(con, branch, row["appointment"]) != row["source_sha"]:
                raise s.Denied("SOURCE_RECEIPT_MISMATCH")
            if prior is not None:
                return prior
            if row["state"] != "APPROVED":
                raise s.Denied("CURRENT_MANAGER_APPROVAL_REQUIRED")
            approval = con.execute(
                "SELECT payload FROM fixture_action_log WHERE proposal=? AND step='APPROVED'",(key,)).fetchone()
            if not approval:
                raise s.Denied("CURRENT_MANAGER_APPROVAL_REQUIRED")
            receipt = json.loads(approval["payload"])
            approval_sha = receipt["receipt_sha256"]
            if (approval_sha != s.digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})
                    or receipt["proposal_sha256"] != expected_sha
                    or receipt["source_receipt_sha256"] != row["source_sha"]
                    or receipt["actor"] != actor):
                raise s.Denied("ACTION_RECEIPT_MISMATCH")
            con.execute("INSERT INTO fixture_followups VALUES (?,'OPEN')",(key,))
            con.execute("UPDATE fixture_proposals SET state='DONE' WHERE id=?",(key,))
            return self._save(con, actor, branch, row, "DONE", command, approval=approval_sha)

    def reverse(self, actor, branch, key, expected_sha, command):
        self._manager(actor, branch)
        self._command(command)
        with self._write(actor, branch) as con:
            row = self._proposal(con, branch, key, expected_sha)
            prior = self._prior(con, actor, branch, command, key, "REVERSED")
            if prior is not None:
                return prior
            if row["state"] != "DONE":
                raise s.Denied("TASK_NOT_REVERSIBLE")
            con.execute("UPDATE fixture_followups SET state='REVERSED' WHERE proposal=?",(key,))
            con.execute("UPDATE fixture_proposals SET state='REVERSED' WHERE id=?",(key,))
            return self._save(con, actor, branch, row, "REVERSED", command)

    def active_task_count(self, actor, branch):
        self._manager(actor, branch)
        with self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch)
            return con.execute(
                "SELECT count(*) FROM fixture_followups t JOIN fixture_proposals p ON p.id=t.proposal "
                "JOIN fixture_action_log a ON a.proposal=p.id AND a.step='DONE' "
                "JOIN appointments b ON (b.id,b.tenant,b.branch)=(p.appointment,p.tenant,p.branch) "
                "JOIN clients c ON (c.tenant,c.branch,c.client)=(b.tenant,b.branch,b.client) "
                "WHERE p.tenant=? AND p.branch=? AND t.state='OPEN' "
                "AND b.state='FIXTURE_CONFIRMED' AND c.consent=1",branch).fetchone()[0]
