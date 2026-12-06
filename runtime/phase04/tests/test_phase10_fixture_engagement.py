from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.phase10_salon import scheduling as s
from experiments.phase10_salon.branch_policy import FixtureBranch
from experiments.phase10_salon.business_pulse import business_pulse, recommend_stock
from experiments.phase10_salon.engagement import FixtureEngagement
from experiments.phase10_salon.visits import FixtureVisits

B, N = s.TEHRAN, s.NORTH
DESK, MANAGER, CASHIER = "fixture:desk", "fixture:manager", "fixture:cashier"
CLIENT, SERVICE, GOODS = "fixture:c1", "fixture:haircut", "fixture:wax"


class TestFixtureEngagement(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "fixture.sqlite"
        self.cal = s.FixtureCalendar(self.db)
        self.visits = FixtureVisits(self.cal)
        self.engage = FixtureEngagement(self.cal)
        rec = self.cal.book(DESK, B, "fixture:book", s.Slot(CLIENT, "fixture:s1", SERVICE, 540))
        self.visit = rec["appointment_id"]
        self.completion = self.visits.complete(
            "fixture:s1", B, "fixture:complete", self.visit, rec["receipt_sha256"], minute=570
        )["receipt_sha256"]

    def opt(self, allowed=True, request="fixture:pref"):
        return self.engage.choose_marketing(CLIENT, B, request, allowed=allowed)

    def review(self, actor=MANAGER, *, branch=B, confirm=True):
        return self.engage.prepare_rebook(actor, branch, "fixture:prepare", self.visit, confirm=confirm)

    def feedback(self, *, client=CLIENT, branch=B, request="fixture:feedback", score=5):
        return self.engage.feedback(client, branch, request, self.visit, score=score)

    def inbox(self):
        return self.engage.inbox(MANAGER, B)

    def sell(self):
        quantities = {SERVICE: 1, GOODS: 4}
        quote = self.visits.quote(CASHIER, B, quantities)
        return self.visits.invoice(CASHIER, B, "fixture:bill", self.visit, self.completion,
                                   quantities, quote["quote_sha256"])["invoice"]

    def test_feedback_has_owner_scope_valid_score_and_dedup(self):
        for args, reason in (({"client": "fixture:c2"}, "VISIT_OWNER_REQUIRED"),
                             ({"branch": N}, "COMPLETION_REQUIRED"),
                             ({"score": True}, "SCORE_INVALID")):
            with self.assertRaisesRegex(s.Denied, reason):
                self.feedback(**args)
        first = self.feedback()
        self.assertEqual(self.feedback(), first)
        with self.assertRaisesRegex(s.Denied, "FEEDBACK_ALREADY_RECORDED"):
            self.feedback(request="fixture:second")
        with self.assertRaisesRegex(s.Denied, "REQUEST_CONFLICT"):
            self.feedback(score=3)
        item, = self.inbox()["items"]
        self.assertEqual(item["id"], first["receipt_sha256"])
        self.assertNotIn(CLIENT, repr(item))

    def test_marketing_needs_specific_consent_and_explicit_manager_review(self):
        with self.assertRaisesRegex(s.Denied, "MARKETING_OPT_IN_REQUIRED"):
            self.review()
        self.opt()
        with self.assertRaisesRegex(s.Denied, "MANAGER_REQUIRED"):
            self.review(actor=DESK)
        with self.assertRaisesRegex(s.Denied, "EXPLICIT_INTERNAL_REVIEW_REQUIRED"):
            self.review(confirm=False)
        result = self.review()
        self.assertEqual(result["detail"]["status"], "INTERNAL_ONLY")
        self.assertFalse(result["external_delivery"])
        self.engage = FixtureEngagement(s.FixtureCalendar(self.db))
        self.assertEqual(self.review(), result)
        self.assertEqual([i["kind"] for i in self.inbox()["items"]], ["REBOOK_REVIEW"])

    def test_opt_out_expires_pending_review_without_erasing_feedback(self):
        self.feedback()
        self.opt()
        self.review()
        self.opt(False, "fixture:opt-out")
        with self.assertRaisesRegex(s.Denied, "MARKETING_OPT_IN_REQUIRED"):
            self.review()
        self.assertEqual([i["kind"] for i in self.inbox()["items"]], ["FEEDBACK"])

    def test_visit_consent_withdrawal_hides_feedback_and_rebook_review(self):
        self.feedback()
        self.opt()
        self.review()
        self.cal.withdraw_consent(DESK, B, CLIENT)
        self.assertEqual(self.inbox()["items"], [])
        with self.assertRaisesRegex(s.Denied, "VISIT_OR_CONSENT_UNAVAILABLE"):
            self.feedback()

    def test_other_tenant_and_non_managers_cannot_read_notice(self):
        self.feedback()
        for actor, branch in ((MANAGER, N), (DESK, B)):
            with self.assertRaisesRegex(s.Denied, "MANAGER_REQUIRED"):
                self.engage.inbox(actor, branch)
        self.assertEqual(self.engage.inbox("fixture:other-manager", s.OTHER)["items"], [])

    def test_access_revocation_applies_to_pending_review_and_inbox(self):
        self.opt()
        branch = FixtureBranch(self.cal)
        branch.change_access("fixture:central-admin", B, "fixture:deny", 0, MANAGER, "SUSPENDED")
        for work in (self.review, self.inbox):
            with self.assertRaisesRegex(s.Denied, "BRANCH_ACCESS_RESTRICTED"):
                work()

    def test_stock_notice_and_suggestion_have_receipt_provenance_and_no_action(self):
        sale = self.sell()
        before = self.inbox()
        self.assertEqual(before, self.inbox())
        item, = [i for i in before["items"] if i["kind"] == "REORDER"]
        self.assertEqual(item["stock_receipt_sha256"], sale["receipt_sha256"])
        suggest = recommend_stock(self.cal, MANAGER, B)["suggestions"]
        self.assertEqual(suggest[0]["source_id"], item["id"])
        self.assertEqual(before, self.inbox())
        self.visits.reverse(MANAGER, B, "fixture:refund", sale["receipt_sha256"])
        self.assertEqual(recommend_stock(self.cal, MANAGER, B)["suggestions"], [])
        self.assertEqual({i["kind"] for i in self.inbox()["items"]}, {"FIXTURE_SALE", "FIXTURE_REVERSE"})

    def test_pulse_does_not_present_journal_net_as_real_or_window_revenue(self):
        sale = self.sell()
        report = business_pulse(self.cal, MANAGER, DESK, B, 540, 600)
        self.assertEqual(report["appointment_window"]["value"], 1)
        self.assertEqual(report["fixture_journal_net"]["source_sha256"], [sale["receipt_sha256"]])
        self.assertIsNone(report["period_revenue"]["amount"])
        self.assertFalse(report["external_delivery"])

    def test_tampered_event_fails_closed(self):
        self.opt()
        with self.cal._connect() as con:
            con.execute("DROP TRIGGER fixture_engagement_no_update")
            con.execute("UPDATE fixture_engagement_events SET payload='{}'")
        with self.assertRaisesRegex(s.Denied, "ENGAGEMENT_SOURCE_INVALID"):
            self.inbox()
