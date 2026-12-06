from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from experiments.phase10_salon import insight, scheduling as s

OWNER="fixture:desk"
BRANCH=s.TEHRAN
SLOT=s.Slot("fixture:c1","fixture:s1","fixture:haircut",540)


class BookingInsightTests(TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lab=s.FixtureCalendar(Path(folder.name)/"fixture.sqlite")

    def book(self):
        return self.lab.book(OWNER,BRANCH,"fixture:book",SLOT)

    def report(self,begin=540,end=570):
        return insight.booking_insight(self.lab,OWNER,BRANCH,begin,end)

    def test_count_is_backed_by_exact_receipt_and_currency_is_not_invented(self):
        appointment=self.book()
        report=self.report()
        self.assertEqual(report["value"],1)
        self.assertEqual(report["source_receipt_sha256"],[appointment["receipt_sha256"]])
        self.assertIsNone(report["currency"])
        self.assertIsNone(report["revenue"]["amount"])
        self.assertFalse(report["live"])
        self.assertFalse(report["execution_authorized"])

    def test_half_open_window_and_valid_empty_result(self):
        self.book()
        self.assertEqual(self.report(510,540)["value"],0)
        self.assertEqual(self.report(540,555)["value"],1)
        with self.assertRaisesRegex(s.Denied,"FIXTURE_WINDOW_INVALID"):
            self.report(540,557)

    def test_retry_does_not_double_count_move_and_cancel_adjust_truthfully(self):
        first=self.book()
        self.assertEqual(self.book(),first)
        self.assertEqual(self.report()["value"],1)
        moved=self.lab.move(OWNER,BRANCH,"fixture:move",first["appointment_id"],replace(SLOT,start_minute=570))
        self.assertEqual(self.report()["value"],0)
        self.assertEqual(self.report(570,600)["source_receipt_sha256"],[moved["receipt_sha256"]])
        self.lab.cancel(OWNER,BRANCH,"fixture:cancel",moved["appointment_id"])
        self.assertEqual(self.report(570,600)["value"],0)

    def test_scope_and_withdrawal_restrict_visibility(self):
        self.book()
        with self.assertRaisesRegex(s.Denied,"SALON_SCOPE_DENIED"):
            insight.booking_insight(self.lab,OWNER,s.OTHER,540,570)
        self.lab.withdraw_consent(OWNER,BRANCH,SLOT.client)
        self.assertEqual(self.report()["source_receipt_sha256"],[])

    def test_inconsistent_or_duplicate_data_is_not_a_metric(self):
        row=self.book()
        for rows in ([row|{"operation":"CANCEL"}],[row,row]):
            with patch.object(self.lab,"calendar",return_value=rows):
                with self.assertRaisesRegex(s.Denied,"FIXTURE_METRIC_SOURCE_INVALID"):
                    self.report()
