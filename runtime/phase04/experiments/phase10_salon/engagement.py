"""Fixture-only feedback, consent-gated rebook review and scoped internal notices."""
import json
from pathlib import Path

from . import commerce as c
from . import scheduling as s
from .branch_policy import permitted
from .internal_action import FixtureActions
from .visits import FixtureVisits, _visit

SCHEMA = "abc.phase10.engagement.v1"
_FILE = Path(__file__).with_name("engagement.sql")


class FixtureEngagement:
    def __init__(self, calendar):
        self._visits = FixtureVisits(calendar)
        self._calendar = calendar
        with calendar._connect() as con:
            con.executescript(_FILE.read_text(encoding="utf-8"))

    @staticmethod
    def _seal(body):
        return body | {"receipt_sha256": s.digest(body)}

    @staticmethod
    def _body(branch, actor, request, kind, detail, index, tip):
        return {"schema": SCHEMA, "scope": "SYNTHETIC_ONLY", "kind": kind, "branch": list(branch),
                "actor": actor, "request": request, "detail": detail, "sequence": index,
                "previous_sha256": tip, "external_delivery": False}

    @classmethod
    def _load(cls, con, branch):
        records = {}
        tip = s.digest([SCHEMA, *branch])
        for row in con.execute(
            "SELECT sequence,actor,request,payload FROM fixture_engagement_events "
            "WHERE tenant=? AND branch=? ORDER BY sequence", branch
        ):
            try:
                sequence = len(records) + 1
                val = json.loads(row["payload"])
                cmd = (row["actor"], row["request"])
                reconstructed = cls._seal(cls._body(branch, *cmd, val["kind"], val["detail"], sequence, tip))
                if row["sequence"] != sequence or row["payload"] != s.encode(reconstructed):
                    raise s.Denied("ENGAGEMENT_SOURCE_INVALID")
                records[cmd], tip = reconstructed, reconstructed["receipt_sha256"]
            except (TypeError, KeyError, ValueError) as exc:
                raise s.Denied("ENGAGEMENT_SOURCE_INVALID") from exc
        return records, tip

    @staticmethod
    def _last(records, kind, key, value):
        return next((r for r in reversed(records.values())
                     if r["kind"] == kind and r["detail"].get(key) == value), None)

    def _append(self, con, branch, actor, request, kind, detail, records, tip):
        previous = records.get((actor, request))
        if previous is not None:
            if previous["kind"] != kind or s.encode(previous["detail"]) != s.encode(detail):
                raise s.Denied("ENGAGEMENT_REQUEST_CONFLICT")
            return previous
        number = len(records) + 1
        fresh = self._seal(self._body(branch, actor, request, kind, detail, number, tip))
        con.execute("INSERT INTO fixture_engagement_events VALUES(?,?,?,?,?,?)",
                    (*branch, number, actor, request, s.encode(fresh)))
        return fresh

    @staticmethod
    def _preference(records, client, consent_revision):
        latest = FixtureEngagement._last(records, "MARKETING_CHOICE", "actor_id", client)
        if (not latest or latest["detail"]["allowed"] is not True
                or latest["detail"]["consent_revision"] != consent_revision):
            raise s.Denied("MARKETING_OPT_IN_REQUIRED")
        return latest["receipt_sha256"]

    @staticmethod
    def _attested(con, branch, visit):
        proof = FixtureVisits._read_completion(con, branch, visit)
        book, _ = FixtureVisits._source(con, branch, visit)
        if proof["booking_sha256"] != book["receipt_sha256"]:
            raise s.Denied("VISIT_COMPLETION_MISMATCH")
        return proof, book

    def choose_marketing(self, client, branch, request, *, allowed):
        c._token(client)
        c._token(request)
        if type(allowed) is not bool:
            raise s.Denied("EXPLICIT_MARKETING_CHOICE_REQUIRED")
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            revision = self._calendar._consent(con, branch, client)
            permitted(con, client, branch, write=True)
            records, tip = self._load(con, branch)
            result = self._append(con, branch, client, request, "MARKETING_CHOICE",
                                  {"actor_id": client, "allowed": allowed, "consent_revision": revision},
                                  records, tip)
            con.commit()
        return result

    def feedback(self, client, branch, request, visit, *, score):
        c._token(client)
        c._token(request)
        _visit(visit)
        if type(score) is not int or not 1 <= score <= 5:
            raise s.Denied("FEEDBACK_SCORE_INVALID")
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            proof, book = self._attested(con, branch, visit)
            if client != book["client_id"]:
                raise s.Denied("FEEDBACK_VISIT_OWNER_REQUIRED")
            permitted(con, client, branch, write=True)
            records, tip = self._load(con, branch)
            prior = self._last(records, "FEEDBACK", "visit", visit)
            if prior and prior["request"] != request:
                raise s.Denied("FEEDBACK_ALREADY_RECORDED")
            result = self._append(con, branch, client, request, "FEEDBACK",
                                  {"visit": visit, "score": score, "completion": proof["receipt_sha256"]},
                                  records, tip)
            con.commit()
        return result

    def prepare_rebook(self, actor, branch, request, visit, *, confirm):
        FixtureActions._manager(actor, branch)
        c._token(request)
        _visit(visit)
        if confirm is not True:
            raise s.Denied("EXPLICIT_INTERNAL_REVIEW_REQUIRED")
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            permitted(con, actor, branch, write=True)
            proof, book = self._attested(con, branch, visit)
            records, tip = self._load(con, branch)
            preference = self._preference(records, book["client_id"], book["consent_revision"])
            prior = self._last(records, "REBOOK_REVIEW", "visit", visit)
            if prior and (prior["actor"], prior["request"]) != (actor, request):
                raise s.Denied("REBOOK_REVIEW_ALREADY_RECORDED")
            result = self._append(con, branch, actor, request, "REBOOK_REVIEW",
                                  {"visit": visit, "completion": proof["receipt_sha256"],
                                   "preference": preference, "status": "INTERNAL_ONLY"}, records, tip)
            con.commit()
        return result

    def inbox(self, actor, branch):
        FixtureActions._manager(actor, branch)
        with self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch)
            records, _ = self._load(con, branch)
            ledger = self._visits._commerce._load(con, branch)
            links = self._visits._linked(con, branch, ledger)
            items = {}
            for event in records.values():
                if event["kind"] not in ("FEEDBACK", "REBOOK_REVIEW"):
                    continue
                detail = event["detail"]
                visit = detail["visit"]
                try:
                    proof, book = self._attested(con, branch, visit)
                    if proof["receipt_sha256"] != detail["completion"]:
                        continue
                    if event["kind"] == "REBOOK_REVIEW" and detail["preference"] != self._preference(
                            records, book["client_id"], book["consent_revision"]):
                        continue
                except s.Denied as exc:
                    if str(exc) in {"VISIT_OR_CONSENT_UNAVAILABLE", "MARKETING_OPT_IN_REQUIRED"}:
                        continue
                    raise
                item = {"kind": event["kind"], "visit": visit}
                if event["kind"] == "FEEDBACK":
                    item["score"] = detail["score"]
                items[event["receipt_sha256"]] = item
            net = c.FixtureCommerce._report(branch, ledger)
            for receipt in ledger.receipts:
                if receipt["checkout"] in links:
                    items[receipt["receipt_sha256"]] = {"kind": "FIXTURE_" + receipt["operation"]}
            for sku in net["reorder_candidates"]:
                source = next((r["receipt_sha256"] for r in reversed(ledger.receipts)
                               if sku in r["stock_delta"]), None)
                if source is None:
                    raise s.Denied("STOCK_NOTICE_SOURCE_REQUIRED")
                items[s.digest(["REORDER", sku, source])] = {"kind": "REORDER", "sku": sku,
                                                           "stock_receipt_sha256": source}
            con.commit()
        return {"scope": "SYNTHETIC_ONLY", "branch": list(branch), "external_delivery": False,
                "items": [{"id": sha, **item} for sha, item in sorted(items.items())],
                "sales_net_minor": net["net_minor"], "unit": net["unit"],
                "sale_as_of_sequence": net["through_sequence"],
                "sales_source_receipt_sha256": net["source_receipt_sha256"]}
