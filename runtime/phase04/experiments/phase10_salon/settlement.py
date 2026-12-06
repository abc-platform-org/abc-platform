"""Reconcile synthetic statements against money receipts; never connect to a provider."""
from dataclasses import asdict, dataclass
from datetime import timedelta
import re

from . import commerce as c
from . import scheduling as s
from .branch_policy import permitted
from .internal_action import FixtureActions

SCHEMA = "abc.phase10.fixture-settlement.v1"


@dataclass(frozen=True)
class FixtureSettlementLine:
    reference: str
    receipt_sha256: str
    amount_minor: int
    unit: str
    minute: int
    state: str


def _line(line):
    if type(line) is not FixtureSettlementLine:
        raise s.Denied("FIXTURE_STATEMENT_REQUIRED")
    c._token(line.reference)
    if (type(line.minute) is not int or not 0 <= line.minute < 1440
            or type(line.receipt_sha256) is not str
            or not re.fullmatch(r"[0-9a-f]{64}", line.receipt_sha256)
            or type(line.amount_minor) is not int or line.unit != c.UNIT
            or type(line.state) is not str or line.state not in {"SETTLED", "PENDING", "DECLINED"}):
        raise s.Denied("FIXTURE_STATEMENT_LINE_INVALID")


class FixtureSettlement:
    def __init__(self, calendar):
        self._commerce = c.FixtureCommerce(calendar)
        self._calendar = calendar

    def reconcile(self, actor, branch, statement, begin, end):
        FixtureActions._manager(actor, branch)
        if type(statement) is not tuple or len(statement) > 1000:
            raise s.Denied("FIXTURE_STATEMENT_REQUIRED")
        if type(begin) is not int or type(end) is not int or not 0 <= begin < end <= 1440:
            raise s.Denied("FIXTURE_STATEMENT_WINDOW_INVALID")
        rows = {}
        references = set()
        for line in statement:
            _line(line)
            if line.reference in references or line.receipt_sha256 in rows:
                raise s.Denied("FIXTURE_STATEMENT_DUPLICATE")
            references.add(line.reference)
            rows[line.receipt_sha256] = line
        with self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch)
            ledger = self._commerce._load(con, branch)
        money = {r["receipt_sha256"]: r for r in ledger.receipts if r["operation"] in {"SALE", "REVERSE"}}
        anomalies = set()
        if money.keys() != rows.keys():
            if money.keys() - rows.keys():
                anomalies.add("MISSING_STATEMENT_LINE")
            if rows.keys() - money.keys():
                anomalies.add("UNKNOWN_SCOPE_OR_RECEIPT")
        for sha in money.keys() & rows.keys():
            rec, line = money[sha], rows[sha]
            if line.amount_minor != rec["amount_minor"]:
                anomalies.add("AMOUNT_MISMATCH")
            if line.state != "SETTLED":
                anomalies.add("NOT_SETTLED")
            if rec["operation"] == "REVERSE":
                original = rows.get(rec["original_receipt_sha256"])
                if original and line.minute < original.minute:
                    anomalies.add("REVERSAL_BEFORE_SALE")
        included = sorted(sha for sha, line in rows.items() if begin <= line.minute < end) if not anomalies else []
        return {
            "definition": SCHEMA, "scope": "SYNTHETIC_ONLY", "branch": list(branch),
            "status": "UNRECONCILED_FIXTURE" if anomalies else "RECONCILED_FIXTURE_ONLY",
            "issues": sorted(anomalies), "unit": c.UNIT, "timezone": "Asia/Tehran",
            "window_start_inclusive": (s.DAY + timedelta(minutes=begin)).isoformat(),
            "window_end_exclusive": (s.DAY + timedelta(minutes=end)).isoformat(),
            "net_minor": None if anomalies else sum(rows[sha].amount_minor for sha in included),
            "source_receipt_sha256": included,
            "statement_sha256": s.digest({"branch": list(branch), "lines": [asdict(rows[k]) for k in sorted(rows)]}),
            "external_settlement_verified": False, "payment_executed": False,
        }
