"""Local-only stock holds backed by currently eligible appointment evidence."""
import json

from . import commerce as c
from . import scheduling as s
from .branch_policy import enabled, permitted
from .internal_action import FixtureActions
from .visits import FixtureVisits, _visit

SCHEMA = "abc.phase10.fixture-material-reservations.v1"


def _request_payload(kind, visit, sku, quantity, source):
    return {"kind": kind, "visit": visit, "sku": sku, "quantity": quantity, "source": source}


def _receipt(branch, actor, request, sequence, previous, details):
    result = {"schema": SCHEMA, "scope": "SYNTHETIC_ONLY", "branch": list(branch),
              "actor": actor, "request": request, "sequence": sequence, "previous_sha256": previous,
              "details": details, "external_effect": False}
    return result | {"receipt_sha256": s.digest(result)}


class _State:
    def __init__(self, branch):
        self.current = {}
        self.by_request = {}
        self.tip = s.digest([SCHEMA, *branch])

    def apply(self, branch, actor, request, details):
        FixtureActions._manager(actor, branch)
        c._token(request)
        kind, visit, sku, quantity, source = (
            details[k] for k in ("kind", "visit", "sku", "quantity", "source")
        )
        _visit(visit)
        if (type(sku) is not str or sku not in c.CATALOG[branch] or c.CATALOG[branch][sku][0] != "GOODS"
                or type(quantity) is not int or not 1 <= quantity <= 99
                or type(source) is not str or len(source) != 64
                or any(ch not in "0123456789abcdef" for ch in source)):
            raise s.Denied("MATERIAL_INPUT_INVALID")
        if set(details) != {"kind", "visit", "sku", "quantity", "source"} or request in self.by_request:
            raise s.Denied("MATERIAL_INPUT_INVALID")
        key = visit, sku
        existing = self.current.get(key)
        if kind == "RESERVE" and existing is None:
            pass
        elif (kind in {"RELEASE", "CONSUME"} and existing
              and source == existing["receipt_sha256"] and quantity == existing["details"]["quantity"]):
            pass
        else:
            raise s.Denied("MATERIAL_TRANSITION_DENIED")
        receipt = _receipt(branch, actor, request, len(self.by_request) + 1, self.tip, details)
        if kind == "RESERVE":
            self.current[key] = receipt
        else:
            del self.current[key]
        self.by_request[request], self.tip = receipt, receipt["receipt_sha256"]
        return receipt

    @classmethod
    def load(cls, con, branch):
        state = cls(branch)
        for row in con.execute(
            "SELECT sequence, request, payload FROM fixture_material_events WHERE tenant=? AND branch=? "
            "ORDER BY sequence", branch
        ):
            try:
                data = json.loads(row["payload"])
                rebuilt = state.apply(branch, data["actor"], row["request"], data["details"])
                if row["sequence"] != rebuilt["sequence"] or row["payload"] != s.encode(rebuilt):
                    raise s.Denied("MATERIAL_RECEIPT_INVALID")
            except (TypeError, ValueError, KeyError, AttributeError) as exc:
                raise s.Denied("MATERIAL_RECEIPT_INVALID") from exc
        return state

    def current_totals(self, con, branch):
        totals, fingerprints = {}, []
        for (visit, sku), hold in self.current.items():
            try:
                booking, _ = FixtureVisits._source(con, branch, visit)
            except s.Denied as exc:
                if str(exc) == "VISIT_OR_CONSENT_UNAVAILABLE":
                    continue
                raise
            if hold["details"]["source"] != booking["receipt_sha256"]:
                continue
            totals[sku] = totals.get(sku, 0) + hold["details"]["quantity"]
            fingerprints.append(hold["receipt_sha256"])
        return totals, sorted(fingerprints)


def reserved_totals(con, branch):
    """All callers pass their own read snapshot or write transaction."""
    return _State.load(con, branch).current_totals(con, branch)[0]


class FixtureMaterials:
    def __init__(self, calendar):
        self._commerce = FixtureVisits(calendar)._commerce
        self._calendar = calendar

    @staticmethod
    def _save(con, branch, state, actor, request, details):
        receipt = state.apply(branch, actor, request, details)
        con.execute("INSERT INTO fixture_material_events VALUES(?,?,?,?,?)",
                    (*branch, receipt["sequence"], request, s.encode(receipt)))
        return receipt

    @staticmethod
    def _prior(state, actor, request, details):
        receipt = state.by_request.get(request)
        if receipt and (receipt["actor"] != actor or s.encode(receipt["details"]) != s.encode(details)):
            raise s.Denied("MATERIAL_REQUEST_CONFLICT")
        return receipt

    def reserve(self, actor, branch, request, visit, sku, quantity, booking_sha256):
        FixtureActions._manager(actor, branch)
        c._token(request)
        _visit(visit)
        if type(sku) is not str or type(quantity) is not int or not 1 <= quantity <= 99:
            raise s.Denied("MATERIAL_INPUT_INVALID")
        details = _request_payload("RESERVE", visit, sku, quantity, booking_sha256)
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            permitted(con, actor, branch, write=True)
            booking, _ = FixtureVisits._source(con, branch, visit)
            if booking["receipt_sha256"] != booking_sha256:
                raise s.Denied("MATERIAL_BOOKING_MISMATCH")
            enabled(con, branch, booking["service_id"])
            state = _State.load(con, branch)
            if prior := self._prior(state, actor, request, details):
                con.commit()
                return prior
            if con.execute("SELECT 1 FROM fixture_visit_invoice WHERE tenant=? AND branch=? AND visit=?",
                           (*branch, visit)).fetchone():
                raise s.Denied("MATERIAL_VISIT_ALREADY_INVOICED")
            ledger = self._commerce._load(con, branch)
            totals, _ = state.current_totals(con, branch)
            if sku not in ledger.stock or ledger.stock[sku] - totals.get(sku, 0) < quantity:
                raise s.Denied("MATERIAL_STOCK_UNAVAILABLE")
            receipt = self._save(con, branch, state, actor, request, details)
            con.commit()
        return receipt

    def release(self, actor, branch, request, visit, sku, quantity, reservation_sha256):
        FixtureActions._manager(actor, branch)
        c._token(request)
        _visit(visit)
        details = _request_payload("RELEASE", visit, sku, quantity, reservation_sha256)
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            permitted(con, actor, branch, write=True)
            state = _State.load(con, branch)
            receipt = self._prior(state, actor, request, details) or self._save(
                con, branch, state, actor, request, details
            )
            con.commit()
        return receipt

    def consume(self, actor, branch, request, visit, sku, quantity, reservation_sha256, completion_sha256):
        FixtureActions._manager(actor, branch)
        c._token(request)
        _visit(visit)
        if any(type(value) is not str or len(value) != 64 or
               any(ch not in "0123456789abcdef" for ch in value)
               for value in (reservation_sha256, completion_sha256)):
            raise s.Denied("MATERIAL_INPUT_INVALID")
        details = _request_payload("CONSUME", visit, sku, quantity, reservation_sha256)
        move = {"sku": sku, "quantity": quantity, "visit": visit, "reservation_sha256": reservation_sha256,
                "completion_sha256": completion_sha256}
        operation = "MATERIAL_CONSUME"
        checkout = c.material_reference(operation, move)
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            permitted(con, actor, branch, write=True)
            state = _State.load(con, branch)
            ledger = self._commerce._load(con, branch)
            prior = self._prior(state, actor, request, details)
            if prior:
                prior_move = ledger.by_request.get((actor, request))
                if prior_move is None:
                    raise s.Denied("MATERIAL_CONSUMPTION_EVIDENCE_MISSING")
                if prior_move.get("material") != move:
                    raise s.Denied("MATERIAL_REQUEST_CONFLICT")
                return {"hold_resolution": prior, "stock_movement": prior_move}
            proof = FixtureVisits._read_completion(con, branch, visit)
            booking, _ = FixtureVisits._source(con, branch, visit)
            original_hold = state.current.get((visit, sku)) if type(sku) is str else None
            if (proof["receipt_sha256"] != completion_sha256
                    or proof["booking_sha256"] != booking["receipt_sha256"]
                    or original_hold is None
                    or original_hold["details"]["source"] != booking["receipt_sha256"]):
                raise s.Denied("MATERIAL_CURRENT_COMPLETION_REQUIRED")
            result = self._save(con, branch, state, actor, request, details)
            receipt = self._commerce._append(con, actor, branch, request, operation, checkout,
                                             ledger=ledger, material=move)
            con.commit()
        return {"hold_resolution": result, "stock_movement": receipt}

    def receive(self, actor, branch, request, sku, quantity, lot):
        FixtureActions._manager(actor, branch)
        c._token(request)
        c._token(lot)
        move = {"sku": sku, "quantity": quantity, "lot": lot}
        operation = "MATERIAL_RECEIVE"
        checkout = c.material_reference(operation, move)
        with self._calendar._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            receipt = self._commerce._append(con, actor, branch, request, operation, checkout, material=move)
            con.commit()
        return receipt

    def availability(self, actor, branch):
        FixtureActions._manager(actor, branch)
        with self._calendar._connect() as con:
            con.execute("BEGIN")
            permitted(con, actor, branch)
            ledger = self._commerce._load(con, branch)
            reserved, holds = _State.load(con, branch).current_totals(con, branch)
            free = {sku: units - reserved.get(sku, 0) for sku, units in ledger.stock.items()}
            if any(q < 0 for q in free.values()):
                raise s.Denied("MATERIAL_STOCK_MISMATCH")
        return {"scope": "SYNTHETIC_ONLY", "branch": list(branch), "on_hand": ledger.stock,
                "reserved": reserved, "available": free, "source_reservation_sha256": holds,
                "source_stock_sha256": [r["receipt_sha256"] for r in ledger.receipts if r["stock_delta"]],
                "external_effect": False}
