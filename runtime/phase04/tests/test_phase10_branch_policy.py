from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from experiments.phase10_salon import commerce as c, scheduling as s
from experiments.phase10_salon.branch_policy import ADMINS, FixtureBranch
from experiments.phase10_salon.internal_action import FixtureActions
from experiments.phase10_salon.visits import FixtureVisits

DESK, OBS, CASHIER, MANAGER = "fixture:desk", "fixture:observer", "fixture:cashier", "fixture:manager"
HAIR, STAFF, CLIENT = "fixture:haircut", "fixture:s1", "fixture:c1"
B, N = s.TEHRAN, s.NORTH
ADMIN = ADMINS[B]


class TestBranchPolicy(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "fixture.db"
        self.calendar = s.FixtureCalendar(self.db)
        self.admin = FixtureBranch(self.calendar)

    def assign(self, actor, mode, revision=0, request="fixture:access"):
        return self.admin.change_access(ADMIN, B, request, revision, actor, mode)

    def book(self, request="fixture:book", minute=540, worker=STAFF):
        return self.calendar.book(DESK, B, request, s.Slot(CLIENT, worker, HAIR, minute))

    def test_suspended_desk_cannot_read_book_or_replay_old_receipt(self):
        booking = self.book()
        self.assign(DESK, "SUSPENDED")
        for action in (self.book, lambda: self.book("fixture:new", 600),
                       lambda: self.calendar.calendar(DESK, B),
                       lambda: self.calendar.client_history(DESK, B, CLIENT),
                       lambda: self.admin.search(DESK, B, "fixture:c")):
            with self.assertRaisesRegex(s.Denied, "BRANCH_ACCESS_RESTRICTED"):
                action()
        self.assertEqual(self.calendar.calendar(OBS, B), [booking])

    def test_read_only_cannot_write_and_reinstatement_has_new_revision(self):
        receipt = self.assign(DESK, "READ_ONLY")
        self.assertEqual(self.calendar.calendar(DESK, B), [])
        with self.assertRaisesRegex(s.Denied, "BRANCH_ACCESS_RESTRICTED"):
            self.book()
        restored = self.assign(DESK, "ACTIVE", 1, "fixture:restore")
        self.assertEqual(restored["previous_sha256"], receipt["receipt_sha256"])
        self.assertEqual(self.admin.audit(ADMIN, B), [receipt, restored])
        self.assertEqual(self.book()["state"], "FIXTURE_CONFIRMED")

    def test_role_ceiling_and_admin_scope(self):
        for who, target, code in ((MANAGER, DESK, "ADMIN_REQUIRED"), (ADMINS[N], DESK, "ADMIN_REQUIRED"),
                                  (ADMIN, "fixture:north-desk", "ROLE_INVALID"),
                                  (ADMIN, ADMIN, "ROLE_INVALID")):
            with self.assertRaisesRegex(s.Denied, code):
                self.admin.change_access(who, B, "fixture:access", 0, target, "ACTIVE")
        self.assign(OBS, "ACTIVE")
        with self.assertRaisesRegex(s.Denied, "BOOKING_ROLE_REQUIRED"):
            self.calendar.book(OBS, B, "fixture:book", s.Slot(CLIENT, STAFF, HAIR, 540))

    def test_revision_retry_and_conflicting_values_after_reopen(self):
        receipt = self.assign(DESK, "READ_ONLY")
        self.admin = FixtureBranch(s.FixtureCalendar(self.db))
        self.assertEqual(self.assign(DESK, "READ_ONLY"), receipt)
        with self.assertRaisesRegex(s.Denied, "CHANGE_CONFLICT"):
            self.assign(DESK, "SUSPENDED")
        with self.assertRaisesRegex(s.Denied, "REVISION_STALE"):
            self.assign(DESK, "ACTIVE", 0, "fixture:other")

    def test_concurrent_settings_at_one_revision_cannot_both_commit(self):
        def worker(i):
            try:
                return self.assign(DESK, "READ_ONLY", 0, f"fixture:access-{i}")["revision"]
            except s.Denied as exc:
                return str(exc)
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(worker, range(2)), [1, "BRANCH_REVISION_STALE"])

    def test_shifts_affect_new_booking_not_confirmed_history(self):
        booking = self.book()
        self.admin.set_shift(ADMIN, B, "fixture:shift", 0, STAFF, HAIR, 600, 660)
        with self.assertRaisesRegex(s.Denied, "OUTSIDE_AVAILABLE_SHIFT"):
            self.book("fixture:outside", 660)
        later = self.book("fixture:later", 600)
        self.assertEqual(self.calendar.calendar(DESK, B), [booking, later])

    def test_disable_service_blocks_new_slots_and_sale_but_not_history_or_north(self):
        prior = self.book()
        commerce = c.FixtureCommerce(self.calendar)
        quote = commerce.quote(CASHIER, B, {HAIR: 1})
        self.admin.set_service(ADMIN, B, "fixture:off", 0, HAIR, False)
        with self.assertRaisesRegex(s.Denied, "SERVICE_DISABLED"):
            self.book("fixture:new", 600)
        with self.assertRaisesRegex(s.Denied, "SERVICE_DISABLED"):
            commerce.post_sale(CASHIER, B, "fixture:new", "fixture:cart", {HAIR: 1}, quote["quote_sha256"])
        self.assertEqual(self.calendar.calendar(DESK, B), [prior])
        north = self.calendar.book("fixture:north-desk", N, "fixture:new",
                                   s.Slot("fixture:n1", "fixture:north-s1", HAIR, 540))
        self.assertNotEqual(prior["appointment_id"], north["appointment_id"])
        self.assertEqual(self.admin.audit(ADMINS[N], N), [])

    def test_search_is_branch_role_consent_scoped_and_not_unrestricted_text(self):
        booking = self.book()
        query = booking["appointment_id"]
        self.assertEqual(self.admin.search(DESK, B, query)["results"][0]["id"], query)
        self.assertEqual(self.admin.search(OBS, B, query)["results"], [])
        self.assertEqual(self.admin.search("fixture:north-desk", N, query)["results"], [])
        with self.assertRaisesRegex(s.Denied, "SCOPE_DENIED"):
            self.admin.search(DESK, N, query)
        with self.assertRaisesRegex(s.Denied, "PREFIX_INVALID"):
            self.admin.search(DESK, B, "fixture:%")
        self.calendar.withdraw_consent(DESK, B, CLIENT)
        self.assertEqual(self.admin.search(ADMIN, B, query)["results"], [])
        self.assertEqual(self.admin.search(ADMIN, B, CLIENT)["results"], [])

    def test_revocation_applies_to_cashier_and_manager_before_execution(self):
        booking = self.book()
        actions = FixtureActions(self.calendar)
        proposed = actions.propose(DESK, B, booking["appointment_id"])
        ids = proposed["proposal"], proposed["proposal_sha256"]
        actions.decide(MANAGER, B, *ids, "fixture:approve", approve=True)
        commerce = c.FixtureCommerce(self.calendar)
        items = {HAIR: 1}
        quote = commerce.quote(CASHIER, B, items)
        self.assign(CASHIER, "SUSPENDED")
        self.assign(MANAGER, "READ_ONLY", 1, "fixture:manager-down")
        with self.assertRaisesRegex(s.Denied, "BRANCH_ACCESS_RESTRICTED"):
            actions.execute(MANAGER, B, *ids, "fixture:execute")
        with self.assertRaisesRegex(s.Denied, "BRANCH_ACCESS_RESTRICTED"):
            commerce.post_sale(CASHIER, B, "fixture:post", "fixture:cart", items, quote["quote_sha256"])
        self.assertEqual(commerce.report(MANAGER, B)["sales"], 0)

    def test_suspended_specialist_cannot_attest_or_take_new_slots(self):
        booking = self.book()
        flow = FixtureVisits(self.calendar)
        self.assign(STAFF, "SUSPENDED")
        with self.assertRaisesRegex(s.Denied, "STAFF_UNAVAILABLE"):
            self.book("fixture:latter", 600)
        with self.assertRaisesRegex(s.Denied, "BRANCH_ACCESS_RESTRICTED"):
            flow.complete(STAFF, B, "fixture:complete", booking["appointment_id"],
                          booking["receipt_sha256"], minute=570)

    def test_audit_is_append_only_and_corruption_stops_operations(self):
        self.assign(DESK, "SUSPENDED")
        with self.calendar._connect() as con:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                con.execute("UPDATE fixture_branch_policy_events SET payload='{}'")
            con.execute("DROP TRIGGER fixture_branch_policy_no_update")
            con.execute("UPDATE fixture_branch_policy_events SET payload='{}'")
        with self.assertRaisesRegex(s.Denied, "BRANCH_POLICY_INVALID"):
            self.calendar.calendar(OBS, B)
