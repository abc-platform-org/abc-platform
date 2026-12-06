from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from experiments.phase10_salon import scheduling as s
from experiments.phase10_salon.branch_policy import FixtureBranch
from experiments.phase10_salon.commerce import FixtureCommerce
from experiments.phase10_salon.material_reservations import FixtureMaterials

B = s.TEHRAN
MANAGER, DESK, CASHIER = "fixture:manager", "fixture:desk", "fixture:cashier"
SKU, SERVICE = "fixture:wax", "fixture:haircut"


class TestReservation(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "materials.sqlite"
        self.calendar = s.FixtureCalendar(self.db)
        self.commerce = FixtureCommerce(self.calendar)
        self.stock = FixtureMaterials(self.calendar)
        self.book = self.calendar.book(DESK, B, "fixture:book",
                                       s.Slot("fixture:c1", "fixture:s1", SERVICE, 540))

    def reserve(self, quantity=4, request="fixture:reserve", booking=None, actor=MANAGER, branch=B):
        book = booking or self.book
        return self.stock.reserve(actor, branch, request, book["appointment_id"],
                                  SKU, quantity, book["receipt_sha256"])

    def availability(self):
        return self.stock.availability(MANAGER, B)

    def release(self, receipt, request="fixture:release"):
        return self.stock.release(MANAGER, B, request, self.book["appointment_id"], SKU,
                                  receipt["details"]["quantity"], receipt["receipt_sha256"])

    def sale(self, qty):
        items = {SKU: qty}
        quote = self.commerce.quote(CASHIER, B, items)
        return self.commerce.post_sale(CASHIER, B, "fixture:sale", "fixture:cart", items, quote["quote_sha256"])

    def test_reservation_is_not_a_sale_or_decrement_and_release_is_linked(self):
        r = self.reserve()
        report = self.availability()
        self.assertEqual((report["on_hand"][SKU], report["reserved"][SKU], report["available"][SKU]),
                         (5, 4, 1))
        self.assertEqual(report["source_reservation_sha256"], [r["receipt_sha256"]])
        self.assertEqual(self.commerce.report(CASHIER, B)["net_minor"], 0)
        release = self.release(r)
        self.assertEqual(release["details"]["source"], r["receipt_sha256"])
        self.assertEqual(self.availability()["available"][SKU], 5)
        self.assertEqual(self.release(r), release)

    def test_held_units_cannot_be_consumed_by_other_checkout(self):
        self.reserve()
        with self.assertRaisesRegex(s.Denied, "STOCK_HELD_FOR_VISIT"):
            self.sale(2)
        allowed = self.sale(1)
        report = self.availability()
        self.assertEqual((report["on_hand"][SKU], report["reserved"][SKU], report["available"][SKU]),
                         (4, 4, 0))
        self.assertEqual(report["source_stock_sha256"], [allowed["receipt_sha256"]])

    def test_restart_and_idempotency(self):
        r = self.reserve()
        self.stock = FixtureMaterials(s.FixtureCalendar(self.db))
        self.assertEqual(r, self.reserve())
        with self.assertRaisesRegex(s.Denied, "MATERIAL_REQUEST_CONFLICT"):
            self.reserve(3)
        with self.assertRaisesRegex(s.Denied, "MATERIAL_TRANSITION_DENIED"):
            self.reserve(1, "fixture:again")
        self.assertEqual(self.availability()["source_reservation_sha256"], [r["receipt_sha256"]])

    def test_move_or_consent_withdrawal_removes_eligibility_without_erasing_receipt(self):
        prior = self.reserve()
        replacement = self.calendar.move(DESK, B, "fixture:move", self.book["appointment_id"],
                                         s.Slot("fixture:c1", "fixture:s1", SERVICE, 600))
        with self.assertRaisesRegex(s.Denied, "VISIT_OR_CONSENT_UNAVAILABLE"):
            self.reserve()
        self.assertEqual(self.availability()["available"][SKU], 5)
        self.release(prior)
        self.reserve(3, "fixture:replacement", replacement)
        self.calendar.withdraw_consent(DESK, B, "fixture:c1")
        self.assertEqual(self.availability()["available"][SKU], 5)
        self.assertEqual(self.availability()["source_reservation_sha256"], [])

    def test_only_manager_and_current_branch_may_hold_for_the_visit(self):
        with self.assertRaisesRegex(s.Denied, "MANAGER_REQUIRED"):
            self.reserve(actor=CASHIER)
        with self.assertRaisesRegex(s.Denied, "VISIT_OR_CONSENT_UNAVAILABLE"):
            self.reserve(actor="fixture:other-manager", branch=s.OTHER)
        with self.assertRaisesRegex(s.Denied, "MATERIAL_BOOKING_MISMATCH"):
            self.reserve(booking=self.book | {"receipt_sha256": "0" * 64})
        FixtureBranch(self.calendar).change_access("fixture:central-admin", B, "fixture:stop", 0,
                                                   MANAGER, "READ_ONLY")
        with self.assertRaisesRegex(s.Denied, "BRANCH_ACCESS_RESTRICTED"):
            self.reserve()

    def test_simultaneous_sale_and_reservation_cannot_both_allocate_last_units(self):
        def try_op(fn):
            try:
                fn()
                return "DONE"
            except s.Denied as exc:
                return str(exc)
        with ThreadPoolExecutor(2) as workers:
            hold = workers.submit(try_op, self.reserve)
            sale = workers.submit(try_op, lambda: self.sale(4))
        self.assertIn((hold.result(), sale.result()),
                      {("DONE", "COMMERCE_STOCK_HELD_FOR_VISIT"), ("MATERIAL_STOCK_UNAVAILABLE", "DONE")})

    def test_failed_material_receipt_and_corruption_fail_closed(self):
        with self.calendar._connect() as con:
            con.execute("CREATE TRIGGER fail_material BEFORE INSERT ON fixture_material_events "
                        "BEGIN SELECT RAISE(ABORT, 'material receipt failed'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "receipt failed"):
            self.reserve()
        self.assertEqual(self.availability()["available"][SKU], 5)
        with self.calendar._connect() as con:
            con.execute("DROP TRIGGER fail_material")
        self.reserve()
        with self.calendar._connect() as con:
            con.execute("DROP TRIGGER fixture_material_no_update")
            con.execute("UPDATE fixture_material_events SET payload='{}'")
        with self.assertRaisesRegex(s.Denied, "MATERIAL_RECEIPT_INVALID"):
            self.sale(1)
