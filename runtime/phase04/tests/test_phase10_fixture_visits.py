from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from experiments.phase10_salon import commerce as c
from experiments.phase10_salon import scheduling as s
from experiments.phase10_salon.rehearse_visits import rehearse
from experiments.phase10_salon.visits import FixtureVisits

BRANCH = s.TEHRAN
CASHIER, MANAGER, DESK = "fixture:cashier", "fixture:manager", "fixture:desk"
SPECIALIST, SERVICE, GOODS = "fixture:s1", "fixture:haircut", "fixture:wax"


class TestVisitInvoice(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "visit.sqlite"
        self.calendar = s.FixtureCalendar(self.db)
        self.flow = FixtureVisits(self.calendar)
        self.commerce = c.FixtureCommerce(self.calendar)
        self.booking = self.calendar.book(DESK, BRANCH, "fixture:book",
                                          s.Slot("fixture:c1", SPECIALIST, SERVICE, 540))
        self.visit = self.booking["appointment_id"]
        self.source = self.booking["receipt_sha256"]

    def finish(self, actor=SPECIALIST, minute=570, request="fixture:attest", sha=None):
        return self.flow.complete(actor, BRANCH, request, self.visit, self.source if sha is None else sha,
                                  minute=minute)

    def post(self, completion, *, actor=CASHIER, branch=BRANCH,
             request="fixture:cash", quantities=None, quote=None):
        items = {SERVICE: 1, GOODS: 2} if quantities is None else quantities
        if quote is None:
            quote = self.flow.quote(actor, branch, items)["quote_sha256"]
        return self.flow.invoice(actor, branch, request, self.visit, completion, items, quote)

    def report(self):
        return self.flow.report(CASHIER, BRANCH)

    def test_end_to_end_reconciles_sale_and_reversal_to_sources(self):
        completion = self.finish()
        self.assertEqual(self.report()["visit_sales"], 0)
        result = self.post(completion["receipt_sha256"])
        linked, sale = result["link"], result["invoice"]
        self.assertEqual(linked["booking_sha256"], self.source)
        self.assertEqual(linked["completion_sha256"], completion["receipt_sha256"])
        self.assertEqual(linked["sale_sha256"], sale["receipt_sha256"])
        report = self.report()
        self.assertEqual((report["visit_net_minor"], report["stock"][GOODS]), (17000, 3))
        self.assertEqual(report["visit_receipt_sha256"], [sale["receipt_sha256"]])
        self.assertNotIn("client_id", repr(result))
        reversal = self.flow.reverse(MANAGER, BRANCH, "fixture:reverse", sale["receipt_sha256"])
        self.assertEqual(reversal["original_receipt_sha256"], sale["receipt_sha256"])
        report = self.report()
        self.assertEqual((report["visit_net_minor"], report["stock"][GOODS]), (0, 5))
        self.assertEqual(report["visit_receipt_sha256"],
                         [sale["receipt_sha256"], reversal["receipt_sha256"]])
        self.assertEqual(self.calendar.calendar(DESK, BRANCH), [self.booking])

    def test_only_assigned_specialist_with_exact_evidence_can_complete_after_end(self):
        cases = [(dict(actor=DESK), "ASSIGNED_SPECIALIST_REQUIRED"),
                 (dict(actor="fixture:s2"), "ASSIGNED_SPECIALIST_REQUIRED"),
                 (dict(minute=569), "COMPLETION_NOT_ELIGIBLE"),
                 (dict(minute=True), "FIXTURE_CLOCK_REQUIRED"),
                 (dict(sha="0" * 64), "COMPLETION_NOT_ELIGIBLE")]
        for kwargs, error in cases:
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(s.Denied, error):
                self.finish(**kwargs)
        rec = self.finish(minute=571)
        self.assertEqual(rec, self.finish(minute=571))
        with self.assertRaisesRegex(s.Denied, "COMPLETION_CONFLICT"):
            self.finish(request="fixture:another", minute=571)

    def test_needs_completion_correct_service_and_matching_quote(self):
        with self.assertRaisesRegex(s.Denied, "COMPLETION_REQUIRED"):
            self.post("0" * 64)
        completion = self.finish()["receipt_sha256"]
        with self.assertRaisesRegex(s.Denied, "COMPLETION_MISMATCH"):
            self.post("0" * 64)
        for items in ({GOODS: 1}, {SERVICE: 2}):
            with self.assertRaisesRegex(s.Denied, "SERVICE_LINE_MISMATCH"):
                self.post(completion, quantities=items)
        with self.assertRaisesRegex(s.Denied, "QUOTE_MISMATCH"):
            self.post(completion, quote="0" * 64)
        self.assertEqual(self.report()["through_sequence"], 0)

    def test_cancelled_after_completion_cannot_be_invoiced(self):
        proof = self.finish()["receipt_sha256"]
        self.calendar.cancel(DESK, BRANCH, "fixture:cancel", self.visit)
        with self.assertRaisesRegex(s.Denied, "VISIT_OR_CONSENT_UNAVAILABLE"):
            self.post(proof)
        self.assertEqual(self.report()["visit_sales"], 0)

    def test_moved_appointment_invalidates_old_completion(self):
        proof = self.finish()["receipt_sha256"]
        new = self.calendar.move(DESK, BRANCH, "fixture:move", self.visit,
                                 s.Slot("fixture:c1", SPECIALIST, SERVICE, 600))
        with self.assertRaisesRegex(s.Denied, "VISIT_OR_CONSENT_UNAVAILABLE"):
            self.post(proof)
        self.visit, self.source = new["appointment_id"], new["receipt_sha256"]
        fresh = self.finish(minute=630, request="fixture:attest-new")["receipt_sha256"]
        self.assertEqual(self.post(fresh)["link"]["booking_sha256"], self.source)

    def test_withdrawal_before_sale_denies_checkout_and_new_attestation(self):
        proof = self.finish()["receipt_sha256"]
        self.calendar.withdraw_consent(DESK, BRANCH, "fixture:c1")
        for fn in (lambda: self.post(proof), self.finish):
            with self.assertRaisesRegex(s.Denied, "VISIT_OR_CONSENT_UNAVAILABLE"):
                fn()
        self.assertEqual(self.report()["through_sequence"], 0)

    def test_cross_branch_and_cross_tenant_checkout_and_lookup_do_not_leak(self):
        proof = self.finish()["receipt_sha256"]
        for actor, branch in (("fixture:north-cashier", c.SISTER), ("fixture:other-cashier", s.OTHER)):
            with self.assertRaisesRegex(s.Denied, "COMPLETION_REQUIRED"):
                self.post(proof, actor=actor, branch=branch)
        with self.assertRaisesRegex(s.Denied, "SCOPE_DENIED"):
            self.flow.report(CASHIER, c.SISTER)
        sale = self.post(proof)["invoice"]
        with self.assertRaisesRegex(s.Denied, "ORIGINAL_UNAVAILABLE"):
            self.flow.reverse("fixture:other-manager", s.OTHER, "fixture:reverse", sale["receipt_sha256"])
        self.assertEqual(self.flow.report("fixture:north-cashier", c.SISTER)["visit_sales"], 0)

    def test_retry_after_restart_is_original_and_different_request_cannot_invoice_twice(self):
        proof = self.finish()["receipt_sha256"]
        sale = self.post(proof)
        self.flow = FixtureVisits(s.FixtureCalendar(self.db))
        self.assertEqual(sale, self.post(proof))
        with self.assertRaisesRegex(s.Denied, "CHECKOUT_ALREADY_POSTED"):
            self.post(proof, request="fixture:other-sale")
        with self.assertRaisesRegex(s.Denied, "REQUEST_CONFLICT"):
            self.post(proof, quantities={SERVICE: 1})
        self.assertEqual(self.report()["visit_sales"], 1)

    def test_concurrent_duplicate_invoice_creates_one_stock_movement(self):
        proof = self.finish()["receipt_sha256"]
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: self.post(proof), range(6)))
        self.assertTrue(all(result == results[0] for result in results))
        self.assertEqual(self.report()["stock"][GOODS], 3)
        self.assertEqual(self.report()["through_sequence"], 1)

    def test_invoice_races_with_cancel_but_both_cannot_succeed(self):
        proof = self.finish()["receipt_sha256"]

        def attempt(fn):
            try:
                fn()
                return "DONE"
            except s.Denied as exc:
                return str(exc)

        with ThreadPoolExecutor(2) as pool:
            invoice = pool.submit(attempt, lambda: self.post(proof))
            cancel = pool.submit(attempt, lambda: self.calendar.cancel(DESK, BRANCH, "fixture:cancel", self.visit))
            outcomes = invoice.result(), cancel.result()
        self.assertIn(outcomes, {("DONE", "FIXTURE_VISIT_ALREADY_INVOICED"),
                                 ("VISIT_OR_CONSENT_UNAVAILABLE", "DONE")})
        self.assertEqual(self.report()["visit_sales"], int(outcomes[0] == "DONE"))

    def test_short_stock_cannot_leave_a_service_charge_or_link(self):
        proof = self.finish()["receipt_sha256"]
        with self.assertRaisesRegex(s.Denied, "STOCK_UNAVAILABLE"):
            self.post(proof, quantities={SERVICE: 1, GOODS: 6})
        self.assertEqual(self.report()["net_minor"], 0)
        self.assertEqual(self.report()["visit_link_sha256"], [])
        self.assertEqual(self.post(proof)["invoice"]["sequence"], 1)

    def test_link_insert_failure_rolls_back_invoice_and_stock(self):
        proof = self.finish()["receipt_sha256"]
        with self.calendar._connect() as con:
            con.execute("CREATE TRIGGER fail_link BEFORE INSERT ON fixture_visit_invoice "
                        "BEGIN SELECT RAISE(ABORT, 'link failed'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "link failed"):
            self.post(proof)
        self.assertEqual(self.report()["through_sequence"], 0)
        self.assertEqual(self.report()["stock"][GOODS], 5)
        with self.calendar._connect() as con:
            con.execute("DROP TRIGGER fail_link")
        self.assertEqual(self.post(proof)["invoice"]["sequence"], 1)

    def test_invoiced_visit_cannot_move_or_cancel_and_cannot_bypass_ledger_route(self):
        proof = self.finish()["receipt_sha256"]
        sale = self.post(proof)["invoice"]
        for fn in (lambda: self.calendar.cancel(DESK, BRANCH, "fixture:cancel", self.visit),
                   lambda: self.calendar.move(DESK, BRANCH, "fixture:move", self.visit,
                                              s.Slot("fixture:c1", SPECIALIST, SERVICE, 600))):
            with self.assertRaisesRegex(s.Denied, "VISIT_ALREADY_INVOICED"):
                fn()
        with self.assertRaisesRegex(s.Denied, "ROLE_DENIED"):
            self.flow.reverse(CASHIER, BRANCH, "fixture:reverse", sale["receipt_sha256"])
        with self.assertRaisesRegex(s.Denied, "VISIT_ROUTE_REQUIRED"):
            self.commerce.reverse_sale(MANAGER, BRANCH, "fixture:reverse", sale["checkout"], sale["receipt_sha256"])
        quote = self.flow.quote(CASHIER, BRANCH, {SERVICE: 1})
        with self.assertRaisesRegex(s.Denied, "VISIT_ROUTE_REQUIRED"):
            self.commerce.post_sale(CASHIER, BRANCH, "fixture:direct", "fixture:visit-fake",
                                    {SERVICE: 1}, quote["quote_sha256"])
        reversed_once = self.flow.reverse(MANAGER, BRANCH, "fixture:reverse", sale["receipt_sha256"])
        self.assertEqual(self.flow.reverse(MANAGER, BRANCH, "fixture:reverse", sale["receipt_sha256"]),
                         reversed_once)
        with self.assertRaisesRegex(s.Denied, "ORIGINAL_UNAVAILABLE"):
            self.flow.reverse(MANAGER, BRANCH, "fixture:second", sale["receipt_sha256"])

    def test_report_distinguishes_walk_in_and_fails_closed_on_missing_link(self):
        proof = self.finish()["receipt_sha256"]
        self.post(proof)
        quote = self.flow.quote(CASHIER, BRANCH, {GOODS: 1})
        self.commerce.post_sale(CASHIER, BRANCH, "fixture:walk-in", "fixture:cart",
                                {GOODS: 1}, quote["quote_sha256"])
        report = self.report()
        self.assertEqual((report["visit_net_minor"], report["net_minor"]), (17000, 19500))
        with self.calendar._connect() as con:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                con.execute("DELETE FROM fixture_visit_invoice")
            con.execute("DROP TRIGGER fixture_visit_invoice_no_delete")
            con.execute("DELETE FROM fixture_visit_invoice")
        with self.assertRaisesRegex(s.Denied, "VISIT_EVIDENCE_INVALID"):
            self.report()
        with self.assertRaisesRegex(s.Denied, "VISIT_EVIDENCE_INVALID"):
            self.post(proof)

    def test_modified_booking_evidence_is_rejected_and_trace_is_reproducible(self):
        with self.calendar._connect() as con:
            con.execute("UPDATE receipts SET payload='{}' WHERE appointment=?", (self.visit,))
        with self.assertRaisesRegex(s.Denied, "VISIT_EVIDENCE_INVALID"):
            self.finish()
        self.assertEqual(rehearse(), rehearse())
