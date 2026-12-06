"""Application-facing Phase 10 controller over existing synthetic domain services."""
from threading import RLock

from . import commerce as c, scheduling as s
from .material_reservations import FixtureMaterials
from .settlement import FixtureSettlement, FixtureSettlementLine
from .studio_search import FixtureStudioSearch
from .visits import FixtureVisits

SCHEMA = "abc.phase10.local-acceptance.v1"
STEPS = ("book", "studio", "reserve", "complete", "consume", "receive",
         "invoice", "reverse", "reconcile", "withdraw")
BRANCH = s.TEHRAN
DESK, STAFF, MANAGER, CASHIER = "fixture:desk", "fixture:s1", "fixture:manager", "fixture:cashier"
CLIENT, SERVICE, GOODS = "fixture:c1", "fixture:haircut", "fixture:wax"


class FixtureProduct:
    """One disposable fictional journey per browser; no provided customer inputs."""
    def __init__(self, path):
        self.calendar = s.FixtureCalendar(path)
        self.visits = FixtureVisits(self.calendar)
        self.stock = FixtureMaterials(self.calendar)
        self.studio = FixtureStudioSearch(self.calendar)
        self.settlement = FixtureSettlement(self.calendar)
        self._done = {}
        self._lock = RLock()

    def _visit(self):
        r = self._done["book"]
        return r["appointment_id"], r["receipt_sha256"]

    def _perform(self, action):
        if action == "book":
            return self.calendar.book(DESK, BRANCH, "fixture:ui-book", s.Slot(CLIENT, STAFF, SERVICE, 540))
        visit, booking_sha = self._visit()
        if action == "studio":
            result = self.studio.start(STAFF, BRANCH, visit, booking_sha, fixture_consent=True)
            return {"ids": [i["id"] for i in result["results"]],
                    "receipt_sha256": s.digest(result)}
        if action == "reserve":
            return self.stock.reserve(MANAGER, BRANCH, "fixture:ui-hold", visit, GOODS, 4, booking_sha)
        if action == "complete":
            return self.visits.complete(STAFF, BRANCH, "fixture:ui-complete", visit, booking_sha, minute=570)
        if action == "consume":
            flow = self.stock.consume(MANAGER, BRANCH, "fixture:ui-consume", visit, GOODS, 4,
                                      self._done["reserve"]["receipt_sha256"],
                                      self._done["complete"]["receipt_sha256"])
            return flow["stock_movement"]
        if action == "receive":
            return self.stock.receive(MANAGER, BRANCH, "fixture:ui-receive", GOODS, 3, "fixture:ui-lot")
        if action == "invoice":
            items = {SERVICE: 1}
            quote = self.visits.quote(CASHIER, BRANCH, items)
            result = self.visits.invoice(CASHIER, BRANCH, "fixture:ui-invoice", visit,
                                         self._done["complete"]["receipt_sha256"], items, quote["quote_sha256"])
            return result["invoice"]
        if action == "reverse":
            return self.visits.reverse(MANAGER, BRANCH, "fixture:ui-reverse",
                                       self._done["invoice"]["receipt_sha256"])
        if action == "reconcile":
            sale, returned = (self._done[x] for x in ("invoice", "reverse"))
            lines = (
                FixtureSettlementLine("fixture:ui-statement-sale", sale["receipt_sha256"],
                                      sale["amount_minor"], c.UNIT, 570, "SETTLED"),
                FixtureSettlementLine("fixture:ui-statement-reversal", returned["receipt_sha256"],
                                      returned["amount_minor"], c.UNIT, 600, "SETTLED"),
            )
            rec = self.settlement.reconcile(MANAGER, BRANCH, lines, 540, 601)
            return rec | {"receipt_sha256": rec["statement_sha256"]}
        if action == "withdraw":
            self.studio.withdraw_visual(STAFF, BRANCH, visit)
            status = {"status": "FIXTURE_VISUAL_WITHDRAWN", "scope": "SYNTHETIC_ONLY"}
            return status | {"receipt_sha256": s.digest(status)}
        raise s.Denied("FIXTURE_ACTION_UNKNOWN")

    def act(self, action, expected_revision):
        if type(action) is not str or action not in STEPS or type(expected_revision) is not int:
            raise s.Denied("FIXTURE_ACTION_INVALID")
        with self._lock:
            current = len(self._done)
            index = STEPS.index(action)
            if action in self._done and index == expected_revision:
                return self.state()
            if current != expected_revision or index != current:
                raise s.Denied("FIXTURE_STEP_NOT_CURRENT")
            self._done[action] = self._perform(action)
            return self.state()

    def search(self, prefix):
        with self._lock:
            return self.studio.search(MANAGER, BRANCH, prefix)

    def state(self):
        with self._lock:
            revision = len(self._done)
            stock, finance = self.stock.availability(MANAGER, BRANCH), self.visits.report(CASHIER, BRANCH)
            rec = self._done.get("reconcile")
            appointment = self._done.get("book")
            return {
                "schema": SCHEMA, "scope": "SYNTHETIC_ONLY", "branch": "TEHRAN_FIXTURE", "revision": revision,
                "next_action": STEPS[revision] if revision < len(STEPS) else None,
                "completed": [{"step": name, "receipt_sha256": self._done[name]["receipt_sha256"]}
                              for name in STEPS[:revision]],
                "appointment": ({"start_at": appointment["start_at"], "end_at": appointment["end_at"],
                                 "receipt_sha256": appointment["receipt_sha256"]} if appointment else None),
                "studio_ids": self._done["studio"]["ids"] if "studio" in self._done else [],
                "stock": {"on_hand": stock["on_hand"][GOODS], "reserved": stock["reserved"].get(GOODS, 0),
                          "available": stock["available"][GOODS]},
                "invoice": {"count": finance["visit_sales"], "journal_net_minor": finance["visit_net_minor"]},
                "reconciliation": {"status": rec["status"] if rec else "NOT_RUN",
                                   "net_minor": rec["net_minor"] if rec else None,
                                   "receipt_sha256": rec["statement_sha256"] if rec else None,
                                   "unit": c.UNIT, "real_settlement": False},
                "external_effect": False, "phase10_release_approved": False,
            }
