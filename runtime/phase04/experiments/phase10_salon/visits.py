"""Synthetic, explicit service completion and appointment-linked checkout."""
from datetime import timedelta
import json
from pathlib import Path
import re

from . import commerce as c
from . import scheduling as s
from .branch_policy import permitted

_SCHEMA = Path(__file__).with_name("visit.sql")
DEFINITION = "abc.phase10.visit-invoice.v1"
_VISIT = re.compile(r"fx-appt-[0-9a-f]{32}\Z")


def _visit(value):
    if type(value) is not str or not _VISIT.fullmatch(value):
        raise s.Denied("VISIT_FIXTURE_ID_REQUIRED")
    return value


def _checkout(branch, visit):
    return c.VISIT_CHECKOUT_PREFIX + s.digest([*branch, visit])[:28]


def _seal(payload):
    return payload | {"receipt_sha256": s.digest(payload)}


def _verified(raw):
    try:
        receipt = json.loads(raw)
        if s.encode(receipt) == raw and receipt == _seal({
                k: v for k, v in receipt.items() if k != "receipt_sha256"}):
            return receipt
    except (ValueError, AttributeError, TypeError):
        pass
    raise s.Denied("VISIT_EVIDENCE_INVALID")


class FixtureVisits:
    def __init__(self, calendar):
        self._commerce = c.FixtureCommerce(calendar)
        self._calendar = calendar
        with calendar._connect() as con:
            con.executescript(_SCHEMA.read_text(encoding="utf-8"))

    @staticmethod
    def _source(con, branch, visit):
        rows = con.execute(
            "SELECT a.*, r.payload, r.operation, r.command_hash, r.actor, r.request, "
            "cl.consent, cl.consent_revision FROM appointments a "
            "JOIN receipts r ON (r.appointment,r.tenant,r.branch)=(a.id,a.tenant,a.branch) "
            "JOIN clients cl ON (cl.client,cl.tenant,cl.branch)=(a.client,a.tenant,a.branch) "
            "WHERE a.id=? AND a.tenant=? AND a.branch=? AND a.state='FIXTURE_CONFIRMED' "
            "AND cl.consent=1 AND r.operation IN ('BOOK','MOVE')", (visit, *branch)
        ).fetchall()
        if len(rows) != 1:
            raise s.Denied("VISIT_OR_CONSENT_UNAVAILABLE")
        row = rows[0]
        rec = _verified(row["payload"])
        expected = {
            "scope": "SYNTHETIC_ONLY", "tenant_id": branch[0], "branch_id": branch[1],
            "appointment_id": visit, "client_id": row["client"], "service_id": row["service"],
            "specialist_id": row["worker"], "consent_revision": row["consent_revision"],
            "operation": row["operation"], "state": "FIXTURE_CONFIRMED", "timezone": "Asia/Tehran",
            "request_fingerprint": row["command_hash"], "live_booking": False,
            "execution_authorized": False,
            "start_at": (s.DAY + timedelta(minutes=row["starts"])).isoformat(),
            "end_at": (s.DAY + timedelta(minutes=row["ends"])).isoformat(),
        }
        if (any(rec.get(k) != v for k, v in expected.items())
                or visit != "fx-appt-" + s.digest([*branch, row["actor"], row["request"]])[:32]):
            raise s.Denied("VISIT_EVIDENCE_INVALID")
        return rec, row["ends"]

    @staticmethod
    def _completion(branch, visit, actor, request, source, service, minute):
        return _seal({
            "definition": DEFINITION, "scope": "SYNTHETIC_ONLY", "kind": "COMPLETED",
            "branch": list(branch), "visit": visit, "actor": actor, "request": request,
            "booking_sha256": source, "service": service, "completed_minute": minute,
        })

    def complete(self, actor, branch, request, visit, booking_sha256, *, minute):
        _visit(visit)
        if type(branch) is not tuple or len(branch) != 2 or any(type(v) is not str for v in branch):
            raise s.Denied("VISIT_OR_CONSENT_UNAVAILABLE")
        c._token(actor)
        c._token(request)
        if type(minute) is not int or not 0 <= minute < 1440:
            raise s.Denied("VISIT_FIXTURE_CLOCK_REQUIRED")
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            source, scheduled_end = self._source(con, branch, visit)
            if actor != source["specialist_id"]:
                raise s.Denied("VISIT_ASSIGNED_SPECIALIST_REQUIRED")
            permitted(con, actor, branch, write=True)
            if minute < scheduled_end or source["receipt_sha256"] != booking_sha256:
                raise s.Denied("VISIT_COMPLETION_NOT_ELIGIBLE")
            prior = con.execute(
                "SELECT visit, actor, request, payload FROM fixture_visit_completion "
                "WHERE tenant=? AND branch=? AND (visit=? OR (actor=? AND request=?))",
                (*branch, visit, actor, request)
            ).fetchall()
            receipt = self._completion(branch, visit, actor, request, booking_sha256,
                                       source["service_id"], minute)
            if prior:
                if len(prior) != 1 or prior[0]["payload"] != s.encode(receipt):
                    raise s.Denied("VISIT_COMPLETION_CONFLICT")
            else:
                con.execute("INSERT INTO fixture_visit_completion VALUES (?,?,?,?,?,?)",
                            (*branch, visit, actor, request, s.encode(receipt)))
            con.commit()
        return receipt

    @staticmethod
    def _link(branch, visit, completion, sale):
        return _seal({
            "definition": DEFINITION, "scope": "SYNTHETIC_ONLY", "kind": "INVOICE_LINKED",
            "branch": list(branch), "visit": visit, "booking_sha256": completion["booking_sha256"],
            "completion_sha256": completion["receipt_sha256"],
            "sale_sha256": sale["receipt_sha256"], "sale_sequence": sale["sequence"],
        })

    def quote(self, actor, branch, quantities):
        return self._commerce.quote(actor, branch, quantities)

    def invoice(self, actor, branch, request, visit, completion_sha256, quantities, quote_sha256):
        c._scope(actor, branch, "SALE")
        c._token(request)
        _visit(visit)
        quote = c._quote(branch, quantities)
        if quote["quote_sha256"] != quote_sha256:
            raise s.Denied("COMMERCE_QUOTE_MISMATCH")
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            permitted(con, actor, branch, write=True)
            completion = self._read_completion(con, branch, visit)
            if completion["receipt_sha256"] != completion_sha256:
                raise s.Denied("VISIT_COMPLETION_MISMATCH")
            service_lines = [(i["sku"], i["quantity"]) for i in quote["lines"] if i["kind"] == "SERVICE"]
            if service_lines != [(completion["service"], 1)]:
                raise s.Denied("VISIT_SERVICE_LINE_MISMATCH")
            checkout = _checkout(branch, visit)
            ledger = c.FixtureCommerce._load(con, branch)
            self._linked(con, branch, ledger)
            prior = ledger.sales.get(checkout)
            if not prior:
                source, scheduled_end = self._source(con, branch, visit)
                expected = self._completion(branch, visit, source["specialist_id"], completion["request"],
                                            source["receipt_sha256"], source["service_id"],
                                            completion["completed_minute"])
                if completion != expected or completion["completed_minute"] < scheduled_end:
                    raise s.Denied("VISIT_COMPLETION_MISMATCH")
            sale = self._commerce._append(con, actor, branch, request, "SALE", checkout, quote, ledger=ledger)
            linked = self._link(branch, visit, completion, sale)
            if not prior:
                con.execute("INSERT INTO fixture_visit_invoice VALUES (?,?,?,?,?)",
                            (*branch, visit, sale["sequence"], s.encode(linked)))
            con.commit()
        return {"invoice": sale, "link": linked}

    @staticmethod
    def _read_completion(con, branch, visit):
        row = con.execute(
            "SELECT actor,request,payload FROM fixture_visit_completion "
            "WHERE tenant=? AND branch=? AND visit=?", (*branch, visit)
        ).fetchone()
        if row is None:
            raise s.Denied("VISIT_COMPLETION_REQUIRED")
        record = _verified(row["payload"])
        if (record.get("visit") != visit or record.get("branch") != list(branch)
                or record.get("actor") != row["actor"] or record.get("request") != row["request"]
                or record.get("definition") != DEFINITION or record.get("kind") != "COMPLETED"
                or record.get("scope") != "SYNTHETIC_ONLY"
                or type(record.get("completed_minute")) is not int
                or not 0 <= record["completed_minute"] < 1440
                or type(record.get("service")) is not str
                or type(record.get("booking_sha256")) is not str):
            raise s.Denied("VISIT_EVIDENCE_INVALID")
        return record

    def _linked(self, con, branch, ledger):
        result = {}
        for row in con.execute(
            "SELECT visit,sequence,payload FROM fixture_visit_invoice WHERE tenant=? AND branch=?", branch
        ):
            visit = row["visit"]
            sale = ledger.sales.get(_checkout(branch, visit))
            completion = self._read_completion(con, branch, visit)
            if (sale is None or sale["sequence"] != row["sequence"]
                    or row["payload"] != s.encode(self._link(branch, visit, completion, sale))):
                raise s.Denied("VISIT_EVIDENCE_INVALID")
            result[sale["checkout"]] = _verified(row["payload"])
        if set(result) != {k for k in ledger.sales if k.startswith(c.VISIT_CHECKOUT_PREFIX)}:
            raise s.Denied("VISIT_EVIDENCE_INVALID")
        return result

    def report(self, actor, branch):
        c._scope(actor, branch)
        with self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch)
            ledger = self._commerce._load(con, branch)
            linked = self._linked(con, branch, ledger)
            con.commit()
        receipts = [r for r in ledger.receipts if r["checkout"] in linked]
        total = self._commerce._report(branch, ledger)
        return total | {
            "visit_sales": len(linked),
            "visit_net_minor": sum(r["amount_minor"] for r in receipts),
            "visit_receipt_sha256": [r["receipt_sha256"] for r in receipts],
            "visit_link_sha256": sorted(r["receipt_sha256"] for r in linked.values()),
        }

    def reverse(self, actor, branch, request, invoice):
        c._scope(actor, branch, "REVERSE")
        c._token(request)
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            permitted(con, actor, branch, write=True)
            ledger = self._commerce._load(con, branch)
            links = self._linked(con, branch, ledger)
            checkout = next((key for key, link in links.items() if link["sale_sha256"] == invoice), None)
            if checkout is None:
                raise s.Denied("COMMERCE_ORIGINAL_UNAVAILABLE")
            result = self._commerce._append(con, actor, branch, request, "REVERSE", checkout,
                                            original=invoice, ledger=ledger)
            con.commit()
        return result
