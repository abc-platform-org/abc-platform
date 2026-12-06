import concurrent.futures
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from experiments.phase10_salon.commerce import FixtureCommerce, OTHER, SISTER, TEHRAN, UNIT
from experiments.phase10_salon.rehearse_commerce import rehearse
from experiments.phase10_salon.scheduling import Denied, FixtureCalendar, Slot

CASHIER, MANAGER = "fixture:cashier", "fixture:manager"
SERVICE, GOODS = "fixture:haircut", "fixture:wax"


class TestFixtureCommerce(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "fixture.sqlite"
        self.cal = FixtureCalendar(self.db)
        self.pos = FixtureCommerce(self.cal)

    def sale(self, items=None, *, request="fixture:sell", checkout="fixture:cart", actor=CASHIER):
        items = {SERVICE: 1, GOODS: 2} if items is None else items
        quote = self.pos.quote(actor, TEHRAN, items)
        return self.pos.post_sale(actor, TEHRAN, request, checkout, items, quote["quote_sha256"])

    def reverse(self, sale, actor=MANAGER, request="fixture:return"):
        return self.pos.reverse_sale(actor, TEHRAN, request, sale["checkout"], sale["receipt_sha256"])

    def report(self):
        return self.pos.report(CASHIER, TEHRAN)

    def test_service_and_goods_in_one_receipt_and_report(self):
        receipt = self.sale()
        self.assertEqual(receipt["amount_minor"], 17000)
        self.assertEqual(receipt["stock_delta"], {GOODS: -2})
        self.assertEqual(receipt["unit"], UNIT)
        self.assertFalse(receipt["external_payment"])
        report = self.report()
        self.assertEqual(report["stock"], {GOODS: 3})
        self.assertEqual(report["net_minor"], 17000)
        self.assertEqual(report["source_receipt_sha256"], [receipt["receipt_sha256"]])
        self.assertEqual(report["external_reconciliation"], "UNAVAILABLE_NO_REAL_SETTLEMENT")

    def test_service_only_changes_no_stock_or_booking(self):
        booking = self.cal.book("fixture:desk", TEHRAN, "fixture:appointment",
                                Slot("fixture:c1", "fixture:s1", SERVICE, 540))
        self.assertEqual(self.sale({SERVICE: 1})["stock_delta"], {})
        self.assertEqual(self.report()["stock"], {GOODS: 5})
        self.assertEqual(self.cal.calendar("fixture:desk", TEHRAN), [booking])

    def test_reversal_has_link_and_restores_exact_quantity(self):
        sale = self.sale()
        reversal = self.reverse(sale)
        self.assertEqual(reversal["original_receipt_sha256"], sale["receipt_sha256"])
        self.assertEqual(reversal["previous_sha256"], sale["receipt_sha256"])
        self.assertEqual(reversal["stock_delta"], {GOODS: 2})
        report = self.report()
        self.assertEqual((report["gross_minor"], report["reversed_minor"], report["net_minor"]),
                         (17000, 17000, 0))
        self.assertEqual(report["stock"], report["opening_stock"])
        self.assertEqual(report["source_receipt_sha256"],
                         [sale["receipt_sha256"], reversal["receipt_sha256"]])

    def test_replay_after_restart_and_after_reversal_is_historical_only(self):
        sale = self.sale()
        reverse = self.reverse(sale)
        self.pos = FixtureCommerce(FixtureCalendar(self.db))
        self.assertEqual(self.sale(), sale)
        self.assertEqual(self.reverse(sale), reverse)
        self.assertEqual(self.report()["through_sequence"], 2)
        self.assertEqual(self.report()["net_minor"], 0)

    def test_same_request_changed_quote_or_checkout_conflicts(self):
        self.sale()
        for kwargs in ({"items": {GOODS: 1}}, {"checkout": "fixture:another"}):
            with self.assertRaisesRegex(Denied, "REQUEST_CONFLICT"):
                self.sale(**kwargs)
        self.assertEqual(self.report()["through_sequence"], 1)

    def test_different_request_or_actor_cannot_double_post_checkout(self):
        self.sale()
        for actor in (CASHIER, MANAGER):
            with self.assertRaisesRegex(Denied, "CHECKOUT_ALREADY_POSTED"):
                self.sale(request="fixture:second", actor=actor)
        self.assertEqual(self.report()["through_sequence"], 1)

    def test_second_reversal_and_wrong_receipt_rejected(self):
        sale = self.sale()
        with self.assertRaisesRegex(Denied, "ORIGINAL_UNAVAILABLE"):
            self.pos.reverse_sale(MANAGER, TEHRAN, "fixture:wrong", sale["checkout"], "0" * 64)
        self.reverse(sale)
        with self.assertRaisesRegex(Denied, "ORIGINAL_UNAVAILABLE"):
            self.reverse(sale, request="fixture:second-return")
        self.assertEqual(self.report()["through_sequence"], 2)

    def test_sibling_branch_and_other_tenant_are_isolated(self):
        sale = self.sale()
        for branch, actor, opening in ((SISTER, "fixture:north-cashier", 3),
                                       (OTHER, "fixture:other-manager", 2)):
            with self.assertRaisesRegex(Denied, "SCOPE_DENIED"):
                self.pos.report(CASHIER, branch)
            self.assertEqual(self.pos.report(actor, branch)["source_receipt_sha256"], [])
            self.assertEqual(self.pos.report(actor, branch)["stock"], {GOODS: opening})
        with self.assertRaisesRegex(Denied, "ORIGINAL_UNAVAILABLE"):
            self.pos.reverse_sale("fixture:other-manager", OTHER, "fixture:return",
                                  sale["checkout"], sale["receipt_sha256"])

    def test_cashier_cannot_reverse_and_observer_cannot_post(self):
        sale = self.sale()
        with self.assertRaisesRegex(Denied, "ROLE_DENIED"):
            self.reverse(sale, actor=CASHIER)
        with self.assertRaisesRegex(Denied, "ROLE_DENIED"):
            self.sale(actor="fixture:observer")
        self.assertEqual(self.report()["reversals"], 0)

    def test_quote_is_canonical_and_not_an_invoice(self):
        q = self.pos.quote(CASHIER, TEHRAN, {GOODS: 2, SERVICE: 1})
        self.assertEqual(q, self.pos.quote(CASHIER, TEHRAN, {SERVICE: 1, GOODS: 2}))
        with self.assertRaisesRegex(Denied, "QUOTE_MISMATCH"):
            self.pos.post_sale(CASHIER, TEHRAN, "fixture:sale", "fixture:cart",
                               {GOODS: 1}, q["quote_sha256"])
        self.assertEqual(self.report()["through_sequence"], 0)

    def test_invalid_inputs_and_short_stock_leave_no_partial_sale(self):
        before = self.report()
        for items in ({}, {GOODS: True}, {GOODS: 0}, {GOODS: 1.5}, {"real-item": 1}):
            with self.assertRaisesRegex(Denied, "ITEMS_INVALID"):
                self.sale(items)
        with self.assertRaisesRegex(Denied, "FIXTURE_ID_REQUIRED"):
            self.sale(request="real-id")
        with self.assertRaisesRegex(Denied, "STOCK_UNAVAILABLE"):
            self.sale({SERVICE: 1, GOODS: 6})
        self.assertEqual(self.report(), before)

    def test_concurrent_retries_commit_one_receipt(self):
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            receipts = list(pool.map(lambda _: self.sale(), range(8)))
        self.assertTrue(all(r == receipts[0] for r in receipts))
        self.assertEqual(self.report()["stock"], {GOODS: 3})

    def test_concurrent_checkouts_do_not_oversell_and_alert_is_derived(self):
        def worker(i):
            try:
                self.sale({GOODS: 4}, request=f"fixture:r{i}", checkout=f"fixture:c{i}")
                return "POSTED"
            except Denied as exc:
                return str(exc)

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(worker, range(2)), ["POSTED", "COMMERCE_STOCK_UNAVAILABLE"])
        self.assertEqual(self.report()["stock"], {GOODS: 1})
        self.assertEqual(self.report()["reorder_candidates"], [GOODS])

    def test_failed_receipt_write_rolls_back_all_effects(self):
        with self.cal._connect() as con:
            con.execute("CREATE TRIGGER fail_post BEFORE INSERT ON fixture_commerce_receipts "
                        "BEGIN SELECT RAISE(ABORT, 'receipt not written'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "receipt not written"):
            self.sale()
        self.assertEqual(self.report()["net_minor"], 0)
        self.assertEqual(self.report()["stock"], {GOODS: 5})
        with self.cal._connect() as con:
            con.execute("DROP TRIGGER fail_post")
        self.assertEqual(self.sale()["sequence"], 1)

    def test_failed_reversal_does_not_restore_stock_until_committed(self):
        sale = self.sale()
        with self.cal._connect() as con:
            con.execute("CREATE TRIGGER fail_reverse BEFORE INSERT ON fixture_commerce_receipts "
                        "BEGIN SELECT RAISE(ABORT, 'reversal not written'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "reversal not written"):
            self.reverse(sale)
        self.assertEqual(self.report()["stock"], {GOODS: 3})
        self.assertEqual(self.report()["net_minor"], 17000)
        with self.cal._connect() as con:
            con.execute("DROP TRIGGER fail_reverse")
        self.assertEqual(self.reverse(sale)["sequence"], 2)
        self.assertEqual(self.report()["stock"], {GOODS: 5})

    def test_concurrent_distinct_reversals_change_stock_once(self):
        sale = self.sale()

        def worker(i):
            try:
                return self.reverse(sale, request=f"fixture:reverse-{i}")["operation"]
            except Denied as exc:
                return str(exc)

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(worker, range(2)), ["REVERSE", "COMMERCE_ORIGINAL_UNAVAILABLE"])
        self.assertEqual(self.report()["stock"], {GOODS: 5})
        self.assertEqual(self.report()["through_sequence"], 2)

    def test_process_death_after_insert_before_commit_does_not_publish_sale(self):
        script = """
import os, sqlite3, sys
from experiments.phase10_salon.commerce import FixtureCommerce, TEHRAN
from experiments.phase10_salon.scheduling import FixtureCalendar
class ExitAtCommit(sqlite3.Connection):
    def commit(self):
        if self.in_transaction:
            os._exit(61)
        super().commit()
real_connect = sqlite3.connect
def injected(*a, **kw):
    return real_connect(*a, factory=ExitAtCommit, **kw)
db = FixtureCalendar(sys.argv[1])
commerce = FixtureCommerce(db)
sqlite3.connect = injected
actor, items = "fixture:cashier", {"fixture:wax": 2}
q = commerce.quote(actor, TEHRAN, items)
commerce.post_sale(actor, TEHRAN, "fixture:sell", "fixture:cart", items, q["quote_sha256"])
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.db)], check=False,
                                env=os.environ.copy(), capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 61, result.stderr.decode())
        self.assertEqual(self.report()["through_sequence"], 0)
        self.assertEqual(self.sale()["sequence"], 1)

    def test_receipts_append_only_and_bad_source_fails_closed(self):
        self.sale()
        with self.cal._connect() as con:
            for sql in ("UPDATE fixture_commerce_receipts SET payload='{}'",
                        "DELETE FROM fixture_commerce_receipts"):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                    con.execute(sql)
            con.execute("DROP TRIGGER fixture_commerce_no_update")
            con.execute("UPDATE fixture_commerce_receipts SET sha256=?", ("0" * 64,))
        with self.assertRaisesRegex(Denied, "RECEIPT_INVALID"):
            self.report()
        with self.assertRaisesRegex(Denied, "RECEIPT_INVALID"):
            self.sale(request="fixture:second", checkout="fixture:second")

    def test_fixture_report_deterministic(self):
        a = rehearse()
        self.assertEqual(a, rehearse())
        self.assertTrue(a["repeat_matches_original"])
        self.assertEqual(a["sister_branch"]["sales"], 0)
        self.assertEqual(a["after_reversal"]["net_minor"], 0)
