from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from experiments.phase10_salon import commerce as c, scheduling as s
from experiments.phase10_salon.branch_policy import FixtureBranch
from experiments.phase10_salon.material_reservations import FixtureMaterials
from experiments.phase10_salon.settlement import FixtureSettlement, FixtureSettlementLine
from experiments.phase10_salon.studio_search import FixtureStudioSearch
from experiments.phase10_salon.visits import FixtureVisits

B = s.TEHRAN
DESK, MANAGER, CASHIER, STAFF = "fixture:desk", "fixture:manager", "fixture:cashier", "fixture:s1"
CLIENT, HAIR, GOODS = "fixture:c1", "fixture:haircut", "fixture:wax"


class TestExitPaths(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "fixture.db"
        self.calendar = s.FixtureCalendar(self.db)
        self.stock, self.commerce = FixtureMaterials(self.calendar), c.FixtureCommerce(self.calendar)
        self.studio = FixtureStudioSearch(self.calendar)
        self.settlement = FixtureSettlement(self.calendar)
        self.book = self.calendar.book(DESK, B, "fixture:book", s.Slot(CLIENT, STAFF, HAIR, 540))
        self.visit, self.book_sha = self.book["appointment_id"], self.book["receipt_sha256"]

    def reserve(self, quantity=4):
        return self.stock.reserve(MANAGER, B, "fixture:hold", self.visit, GOODS, quantity, self.book_sha)

    def finish(self):
        return FixtureVisits(self.calendar).complete(STAFF, B, "fixture:finish", self.visit, self.book_sha,
                                                     minute=570)["receipt_sha256"]

    def use(self, reservation, completion, *, request="fixture:consume", actor=MANAGER, quantity=4):
        return self.stock.consume(actor, B, request, self.visit, GOODS, quantity, reservation, completion)

    def sell(self, count=1):
        items = {GOODS: count}
        q = self.commerce.quote(CASHIER, B, items)
        return self.commerce.post_sale(CASHIER, B, "fixture:sale", "fixture:cart", items, q["quote_sha256"])

    def test_material_receipt_requires_completion_and_replays_without_new_cost_or_sale(self):
        held = self.reserve()["receipt_sha256"]
        with self.assertRaisesRegex(s.Denied, "VISIT_COMPLETION_REQUIRED"):
            self.use(held, "0" * 64)
        cp = self.finish()
        with self.assertRaisesRegex(s.Denied, "MATERIAL_CURRENT_COMPLETION_REQUIRED"):
            self.use(held, "0" * 64)
        with self.assertRaisesRegex(s.Denied, "MATERIAL_TRANSITION_DENIED"):
            self.use(held, cp, quantity=3)
        result = self.use(held, cp)
        self.stock = FixtureMaterials(s.FixtureCalendar(self.db))
        self.assertEqual(self.use(held, cp), result)
        report = self.commerce.report(CASHIER, B)
        self.assertEqual(report["stock"][GOODS], 1)
        self.assertEqual(report["net_minor"], 0)
        self.assertEqual(report["material_receipt_sha256"], [result["stock_movement"]["receipt_sha256"]])
        self.assertEqual(report["source_receipt_sha256"], [])
        self.assertEqual(result["stock_movement"]["payment_state"], "NO_PAYMENT")
        self.assertEqual(self.stock.availability(MANAGER, B)["reserved"], {})

    def test_cannot_consume_more_than_once_with_different_command(self):
        held, cp = self.reserve()["receipt_sha256"], self.finish()
        self.use(held, cp)
        with self.assertRaisesRegex(s.Denied, "MATERIAL_CURRENT_COMPLETION_REQUIRED"):
            self.use(held, cp, request="fixture:again")
        with self.assertRaisesRegex(s.Denied, "SCOPED_MANAGER_REQUIRED"):
            self.use(held, cp, actor=CASHIER)
        self.assertEqual(self.commerce.report(CASHIER, B)["stock"], {GOODS: 1})

    def test_consumption_rollback_preserves_hold_if_stock_receipt_fails(self):
        held, cp = self.reserve()["receipt_sha256"], self.finish()
        with self.calendar._connect() as con:
            con.execute("CREATE TRIGGER reject_movement BEFORE INSERT ON fixture_commerce_receipts "
                        "BEGIN SELECT RAISE(ABORT, 'movement not committed'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "movement not committed"):
            self.use(held, cp)
        self.assertEqual(self.stock.availability(MANAGER, B)["reserved"], {GOODS: 4})
        self.assertEqual(self.commerce.report(CASHIER, B)["stock"], {GOODS: 5})

    def test_competing_release_and_consumption_cannot_both_win(self):
        held, cp = self.reserve()["receipt_sha256"], self.finish()

        def attempt(fn):
            try:
                fn()
                return "DONE"
            except s.Denied as exc:
                return str(exc)
        with ThreadPoolExecutor(2) as pool:
            one = pool.submit(attempt, lambda: self.stock.release(
                MANAGER, B, "fixture:release", self.visit, GOODS, 4, held))
            two = pool.submit(attempt, lambda: self.use(held, cp))
        self.assertIn((one.result(), two.result()),
                      {("DONE", "MATERIAL_CURRENT_COMPLETION_REQUIRED"), ("MATERIAL_TRANSITION_DENIED", "DONE")})

    def test_receive_fixture_lot_is_idempotent_and_sale_can_use_received_units(self):
        args = (MANAGER, B, "fixture:deliver", GOODS, 8, "fixture:lot")
        arrival = self.stock.receive(*args)
        self.assertEqual(self.stock.receive(*args), arrival)
        with self.assertRaisesRegex(s.Denied, "MATERIAL_ALREADY_POSTED"):
            self.stock.receive(MANAGER, B, "fixture:again", GOODS, 8, "fixture:lot")
        self.sell(9)
        report = self.commerce.report(CASHIER, B)
        self.assertEqual(report["stock"], {GOODS: 4})
        self.assertEqual(report["sales"], 1)
        self.assertEqual(report["net_minor"], 22500)
        self.assertEqual(self.stock.availability("fixture:other-manager", s.OTHER)["on_hand"], {GOODS: 2})

    def test_studio_search_only_projects_verified_ids_and_evidence(self):
        with self.assertRaisesRegex(s.Denied, "STUDIO_FIXTURE_CONSENT_REQUIRED"):
            self.studio.start(STAFF, B, self.visit, self.book_sha, fixture_consent=False)
        with self.assertRaisesRegex(s.Denied, "STUDIO_ASSIGNED_SPECIALIST_REQUIRED"):
            self.studio.start(DESK, B, self.visit, self.book_sha, fixture_consent=True)
        with self.assertRaisesRegex(s.Denied, "STUDIO_BOOKING_EVIDENCE_MISMATCH"):
            self.studio.start(STAFF, B, self.visit, "0" * 64, fixture_consent=True)
        pair = self.studio.start(STAFF, B, self.visit, self.book_sha, fixture_consent=True)["results"]
        for item in pair:
            self.assertEqual(set(item), {"kind", "id", "evidence_sha256"})
            report = self.studio.search(MANAGER, B, item["id"][:-8])
            self.assertEqual(report["results"], [item])
            self.assertFalse(report["execution_authorized"])
            self.assertEqual(self.studio.search(DESK, B, item["id"])["results"], [])
            self.assertEqual(self.studio.search("fixture:other-manager", s.OTHER, item["id"])["results"], [])
            self.assertEqual(FixtureStudioSearch(self.calendar).search(MANAGER, B, item["id"])["results"], [])
        with self.assertRaisesRegex(s.Denied, "STUDIO_SEARCH_PREFIX_INVALID"):
            self.studio.search(MANAGER, B, "fx-look-%")

    def test_visual_withdrawal_and_new_session_do_not_resurrect_old_ids(self):
        first = self.studio.start(STAFF, B, self.visit, self.book_sha, fixture_consent=True)["results"]
        self.studio.withdraw_visual(STAFF, B, self.visit)
        next_pair = self.studio.start(STAFF, B, self.visit, self.book_sha, fixture_consent=True)["results"]
        self.assertNotEqual(first, next_pair)
        for old in first:
            self.assertEqual(self.studio.search(STAFF, B, old["id"])["results"], [])

    def test_booking_withdrawal_or_staff_suspension_hides_studio_results(self):
        rec = self.studio.start(STAFF, B, self.visit, self.book_sha, fixture_consent=True)["results"][0]
        branch = FixtureBranch(self.calendar)
        branch.change_access("fixture:central-admin", B, "fixture:suspend", 0, STAFF, "SUSPENDED")
        with self.assertRaisesRegex(s.Denied, "BRANCH_ACCESS_RESTRICTED"):
            self.studio.search(STAFF, B, rec["id"])
        self.calendar.withdraw_consent(DESK, B, CLIENT)
        self.assertEqual(self.studio.search(MANAGER, B, rec["id"])["results"], [])

    def test_settlement_uses_half_open_event_window_and_not_material_receipts(self):
        self.stock.receive(MANAGER, B, "fixture:delivery", GOODS, 2, "fixture:lot")
        orig = self.sell()
        credit = self.commerce.reverse_sale(MANAGER, B, "fixture:refund", orig["checkout"], orig["receipt_sha256"])
        lines = (FixtureSettlementLine("fixture:bank-sale", orig["receipt_sha256"], 2500, c.UNIT, 540, "SETTLED"),
                 FixtureSettlementLine("fixture:bank-rev", credit["receipt_sha256"], -2500, c.UNIT, 600, "SETTLED"))
        first = self.settlement.reconcile(MANAGER, B, lines, 540, 600)
        self.assertEqual(first["net_minor"], 2500)
        self.assertEqual(first["source_receipt_sha256"], [orig["receipt_sha256"]])
        second = self.settlement.reconcile(MANAGER, B, lines, 540, 601)
        self.assertEqual(second["net_minor"], 0)
        self.assertFalse(second["external_settlement_verified"])
        self.assertFalse(second["payment_executed"])

    def test_settlement_rejects_missing_mismatch_duplicate_and_wrong_branch(self):
        sale = self.sell()
        line = FixtureSettlementLine("fixture:bank-sale", sale["receipt_sha256"], 2500, c.UNIT, 540, "SETTLED")
        for statement, reason in (((), "MISSING_STATEMENT_LINE"), ((replace(line, amount_minor=5),), "AMOUNT_MISMATCH"),
                                  ((replace(line, state="PENDING"),), "NOT_SETTLED")):
            result = self.settlement.reconcile(MANAGER, B, statement, 540, 600)
            self.assertIn(reason, result["issues"])
            self.assertIsNone(result["net_minor"])
        with self.assertRaisesRegex(s.Denied, "FIXTURE_STATEMENT_DUPLICATE"):
            self.settlement.reconcile(MANAGER, B, (line, line), 540, 600)
        foreign = self.settlement.reconcile("fixture:other-manager", s.OTHER, (line,), 540, 600)
        self.assertIn("UNKNOWN_SCOPE_OR_RECEIPT", foreign["issues"])

    def test_settlement_reversal_timestamp_cannot_precede_original(self):
        sale = self.sell()
        reverse = self.commerce.reverse_sale(MANAGER, B, "fixture:reverse", sale["checkout"], sale["receipt_sha256"])
        lines = (FixtureSettlementLine("fixture:line1", sale["receipt_sha256"], 2500, c.UNIT, 541, "SETTLED"),
                 FixtureSettlementLine("fixture:line2", reverse["receipt_sha256"], -2500, c.UNIT, 540, "SETTLED"))
        result = self.settlement.reconcile(MANAGER, B, lines, 540, 600)
        self.assertEqual(result["issues"], ["REVERSAL_BEFORE_SALE"])
