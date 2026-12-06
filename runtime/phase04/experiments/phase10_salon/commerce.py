"""Offline sale and stock rehearsal; no payment, customer, or production adapter."""
from collections.abc import Mapping
import json
from pathlib import Path
from types import MappingProxyType

from .branch_policy import enabled, permitted
from .scheduling import Denied, FixtureCalendar, NORTH, OTHER, REQUEST, TEHRAN, digest, encode

_SCHEMA = Path(__file__).with_name("commerce.sql")
DEFINITION = "abc.phase10.fixture-commerce.v1"
VISIT_CHECKOUT_PREFIX = "fixture:visit-"
UNIT = "XTS"  # test currency only; integer fixture minor units
SISTER = NORTH
# Item -> (kind, unit price, opening stock or None, low stock level or None).
CATALOG = MappingProxyType({
    TEHRAN: MappingProxyType({"fixture:haircut": ("SERVICE", 12000, None, None),
                             "fixture:wax": ("GOODS", 2500, 5, 1)}),
    SISTER: MappingProxyType({"fixture:haircut": ("SERVICE", 13000, None, None),
                             "fixture:wax": ("GOODS", 2600, 3, 1)}),
    OTHER: MappingProxyType({"fixture:haircut": ("SERVICE", 15000, None, None),
                            "fixture:wax": ("GOODS", 3000, 2, 1)}),
})
ROLES = MappingProxyType({
    "fixture:cashier": (TEHRAN, frozenset(("SALE",))),
    "fixture:manager": (TEHRAN, frozenset(("SALE", "REVERSE"))),
    "fixture:observer": (TEHRAN, frozenset()),
    "fixture:north-cashier": (SISTER, frozenset(("SALE",))),
    "fixture:other-cashier": (OTHER, frozenset(("SALE",))),
    "fixture:other-manager": (OTHER, frozenset(("SALE", "REVERSE"))),
})


def _scope(actor, branch, operation=None):
    role = ROLES.get(actor) if type(actor) is str else None
    if not role or type(branch) is not tuple or branch != role[0]:
        raise Denied("COMMERCE_SCOPE_DENIED")
    if operation is not None and operation not in role[1]:
        raise Denied("COMMERCE_ROLE_DENIED")


def _token(value):
    if type(value) is not str or not REQUEST.fullmatch(value):
        raise Denied("COMMERCE_FIXTURE_ID_REQUIRED")
    return value


def _quote(branch, quantities):
    if not isinstance(quantities, Mapping) or not 1 <= len(quantities) <= 10:
        raise Denied("COMMERCE_ITEMS_INVALID")
    lines = []
    for sku, quantity in quantities.items():
        item = CATALOG[branch].get(sku) if type(sku) is str else None
        if not item or type(quantity) is not int or not 1 <= quantity <= 99:
            raise Denied("COMMERCE_ITEMS_INVALID")
        kind, price, _, _ = item
        lines.append({"sku": sku, "kind": kind, "quantity": quantity,
                      "unit_minor": price, "line_minor": price * quantity})
    lines.sort(key=lambda line: line["sku"])
    body = {"definition": DEFINITION, "branch": list(branch), "unit": UNIT, "lines": lines,
            "total_minor": sum(line["line_minor"] for line in lines)}
    return {**body, "quote_sha256": digest(body)}


class _Ledger:
    def __init__(self, branch):
        self.branch = branch
        self.stock = {s: d[2] for s, d in CATALOG[branch].items() if d[0] == "GOODS"}
        self.opening = self.stock.copy()
        self.tip = digest({"definition": DEFINITION, "branch": list(branch),
                           "catalog": dict(CATALOG[branch])})
        self.receipts = []
        self.sales = {}
        self.reversed = set()
        self.by_request = {}
        self.gross = self.returns = 0

    def apply(self, actor, request, operation, reference, quote=None, original=None):
        _scope(actor, self.branch, operation)
        _token(request)
        _token(reference)
        if (actor, request) in self.by_request:
            raise Denied("COMMERCE_REQUEST_CONFLICT")
        if operation == "SALE":
            if reference in self.sales or original is not None:
                raise Denied("COMMERCE_CHECKOUT_ALREADY_POSTED")
            expected = _quote(self.branch, {x["sku"]: x["quantity"] for x in quote["lines"]})
            if encode(expected) != encode(quote):
                raise Denied("COMMERCE_QUOTE_MISMATCH")
            stock_delta = {x["sku"]: -x["quantity"] for x in quote["lines"] if x["kind"] == "GOODS"}
            if any(self.stock[s] + units < 0 for s, units in stock_delta.items()):
                raise Denied("COMMERCE_STOCK_UNAVAILABLE")
            amount = quote["total_minor"]
        else:
            sale = self.sales.get(reference)
            if (not sale or original != sale["receipt_sha256"] or reference in self.reversed
                    or quote is not None):
                raise Denied("COMMERCE_ORIGINAL_UNAVAILABLE")
            stock_delta = {sku: -units for sku, units in sale["stock_delta"].items()}
            amount = -sale["amount_minor"]
        body = {
            "definition": DEFINITION, "scope": "SYNTHETIC_ONLY", "branch": list(self.branch),
            "sequence": len(self.receipts) + 1, "previous_sha256": self.tip,
            "actor": actor, "request": request, "operation": operation, "checkout": reference,
            "quote": quote, "original_receipt_sha256": original,
            "stock_delta": stock_delta, "amount_minor": amount, "unit": UNIT,
            "payment_state": "FIXTURE_POSTED" if operation == "SALE" else "FIXTURE_REVERSED",
            "external_payment": False,
        }
        receipt = {**body, "receipt_sha256": digest(body)}
        if operation == "SALE":
            self.sales[reference] = receipt
            self.gross += amount
        else:
            self.reversed.add(reference)
            self.returns -= amount
        for sku, units in stock_delta.items():
            self.stock[sku] += units
        self.tip = receipt["receipt_sha256"]
        self.receipts.append(receipt)
        self.by_request[actor, request] = receipt
        return receipt


class FixtureCommerce:
    """Transactions and reports for the exact local fixture calendar store."""

    def __init__(self, calendar):
        if type(calendar) is not FixtureCalendar:
            raise Denied("FIXTURE_CALENDAR_REQUIRED")
        self._calendar = calendar
        with calendar._connect() as con:
            con.executescript(_SCHEMA.read_text(encoding="utf-8"))

    @staticmethod
    def _load(con, branch):
        ledger = _Ledger(branch)
        for row in con.execute(
            "SELECT sequence, actor, request, payload, sha256 FROM fixture_commerce_receipts "
            "WHERE tenant=? AND branch=? ORDER BY sequence", branch
        ):
            try:
                payload = json.loads(row["payload"])
                rebuilt = ledger.apply(row["actor"], row["request"], payload["operation"],
                                       payload["checkout"], payload["quote"],
                                       payload["original_receipt_sha256"])
                if (row["sequence"] != rebuilt["sequence"] or row["sha256"] != ledger.tip
                        or row["payload"] != encode(rebuilt)):
                    raise Denied("COMMERCE_RECEIPT_INVALID")
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                raise Denied("COMMERCE_RECEIPT_INVALID") from exc
        return ledger

    def quote(self, actor, branch, quantities):
        _scope(actor, branch)
        with self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch)
        return _quote(branch, quantities)

    def post_sale(self, actor, branch, request, checkout, quantities, quote_sha256):
        _scope(actor, branch, "SALE")
        _token(checkout)
        if checkout.startswith(VISIT_CHECKOUT_PREFIX):
            raise Denied("COMMERCE_VISIT_ROUTE_REQUIRED")
        quote = _quote(branch, quantities)
        if quote_sha256 != quote["quote_sha256"]:
            raise Denied("COMMERCE_QUOTE_MISMATCH")
        return self._post(actor, branch, request, "SALE", checkout, quote=quote)

    def reverse_sale(self, actor, branch, request, checkout, original_receipt_sha256):
        _token(checkout)
        if checkout.startswith(VISIT_CHECKOUT_PREFIX):
            raise Denied("COMMERCE_VISIT_ROUTE_REQUIRED")
        return self._post(actor, branch, request, "REVERSE", checkout,
                          original=original_receipt_sha256)

    def _post(self, actor, branch, request, operation, checkout, quote=None, original=None):
        _scope(actor, branch, operation)
        _token(request)
        _token(checkout)
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            receipt = self._append(con, actor, branch, request, operation, checkout, quote, original)
            con.commit()
        return receipt

    def _append(self, con, actor, branch, request, operation, checkout, quote=None, original=None, *, ledger=None):
        """Shared fixture append; caller owns the enclosing immediate transaction."""
        permitted(con, actor, branch, write=True)
        if ledger is None:
            ledger = self._load(con, branch)
        prior = ledger.by_request.get((actor, request))
        if prior is not None:
            if (prior["operation"], prior["checkout"], prior["quote"],
                    prior["original_receipt_sha256"]) != (operation, checkout, quote, original):
                raise Denied("COMMERCE_REQUEST_CONFLICT")
            return prior
        if operation == "SALE":
            from .material_reservations import reserved_totals
            reserved = reserved_totals(con, branch)
            for line in quote["lines"]:
                if line["kind"] == "SERVICE":
                    enabled(con, branch, line["sku"])
                elif reserved.get(line["sku"], 0) and (
                    ledger.stock[line["sku"]] - reserved[line["sku"]] < line["quantity"]
                ):
                    raise Denied("COMMERCE_STOCK_HELD_FOR_VISIT")
        receipt = ledger.apply(actor, request, operation, checkout, quote, original)
        con.execute("INSERT INTO fixture_commerce_receipts VALUES (?,?,?,?,?,?,?)",
                    (*branch, receipt["sequence"], actor, request, encode(receipt), ledger.tip))
        return receipt

    def report(self, actor, branch):
        _scope(actor, branch)
        with self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch)
            ledger = self._load(con, branch)
            con.commit()
        return self._report(branch, ledger)

    @staticmethod
    def _report(branch, ledger):
        return {
            "definition": DEFINITION, "scope": "SYNTHETIC_ONLY", "branch": list(branch),
            "through_sequence": len(ledger.receipts), "unit": UNIT, "live": False,
            "source_receipt_sha256": [r["receipt_sha256"] for r in ledger.receipts],
            "source": "fixture commerce receipt journal and pinned opening catalog",
            "sales": len(ledger.sales), "reversals": len(ledger.reversed),
            "gross_minor": ledger.gross, "reversed_minor": ledger.returns,
            "net_minor": ledger.gross - ledger.returns,
            "opening_stock": ledger.opening, "stock": ledger.stock,
            "reorder_candidates": sorted(s for s, q in ledger.stock.items() if q <= CATALOG[branch][s][3]),
            "external_reconciliation": "UNAVAILABLE_NO_REAL_SETTLEMENT",
        }
