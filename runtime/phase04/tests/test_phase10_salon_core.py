from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase

from experiments.phase10_salon import scheduling as s

DESK = "fixture:desk"
OBS = "fixture:observer"
A = s.TEHRAN
B = s.OTHER
FIRST = s.Slot("fixture:c1", "fixture:s1", "fixture:haircut", 540)


class SalonCoreTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "synthetic.sqlite"
        self.lab = s.FixtureCalendar(self.path)

    def book(self, name="fixture:r1", slot=FIRST):
        return self.lab.book(DESK, A, name, slot)

    def test_booking_returns_verifiable_receipt_and_scoped_history(self):
        r = self.book()
        self.assertEqual(r["state"],"FIXTURE_CONFIRMED")
        self.assertFalse(r["live_booking"])
        self.assertFalse(r["execution_authorized"])
        self.assertEqual(r["start_at"],"2026-12-07T09:00:00+03:30")
        self.assertEqual(r["end_at"],"2026-12-07T09:30:00+03:30")
        self.assertEqual(r["receipt_sha256"],s.digest({k:v for k,v in r.items() if k!="receipt_sha256"}))
        self.assertEqual(self.lab.calendar(OBS,A),[r])
        self.assertEqual(self.lab.client_history(OBS,A,FIRST.client),[r])

    def test_reopen_and_repeat_is_idempotent_but_payload_change_is_not(self):
        r=self.book()
        self.lab=s.FixtureCalendar(self.path)
        self.assertEqual(self.book(),r)
        with self.assertRaisesRegex(s.Denied,"IDEMPOTENCY_CONFLICT"):
            self.book(slot=replace(FIRST,start_minute=570))
        self.assertEqual(self.lab.calendar(DESK,A),[r])

    def test_overlap_guards_and_touching_slots(self):
        self.book()
        with self.assertRaisesRegex(s.Denied,"SPECIALIST_TIME_CONFLICT"):
            self.book("fixture:r2",replace(FIRST,client="fixture:c2",start_minute=555))
        with self.assertRaisesRegex(s.Denied,"CLIENT_TIME_CONFLICT"):
            self.book("fixture:r3",replace(FIRST,worker="fixture:s2"))
        self.assertEqual(self.book("fixture:r4",replace(FIRST,start_minute=570))["state"],"FIXTURE_CONFIRMED")

    def test_shared_salon_capacity_prevents_third_parallel_booking(self):
        self.book()
        self.book("fixture:r2",replace(FIRST,client="fixture:c2",worker="fixture:s2",start_minute=555))
        with self.assertRaisesRegex(s.Denied,"SALON_CAPACITY_FULL"):
            self.book("fixture:r3",replace(FIRST,client="fixture:c3",worker="fixture:s3",start_minute=555))

    def test_role_and_scope_fail_before_calendar_or_booking(self):
        with self.assertRaisesRegex(s.Denied,"BOOKING_ROLE_REQUIRED"):
            self.lab.book(OBS,A,"fixture:r1",FIRST)
        for operation in (
                lambda:self.lab.book(DESK,B,"fixture:r1",FIRST),
                lambda:self.lab.calendar(DESK,B),
                lambda:self.lab.client_history(DESK,B,FIRST.client)):
            with self.assertRaisesRegex(s.Denied,"SALON_SCOPE_DENIED"):
                operation()
        r=self.book()
        with self.assertRaisesRegex(s.Denied,"CURRENT_APPOINTMENT_UNAVAILABLE"):
            self.lab.cancel("fixture:other-desk",B,"fixture:other-cancel",r["appointment_id"])
        self.assertEqual(self.lab.calendar("fixture:other-desk",B),[])

    def test_consent_worker_service_and_shift_fail_closed(self):
        for edits, reason in (
                ({"client":"fixture:c4"},"CUSTOMER_OR_CONSENT_UNAVAILABLE"),
                ({"client":"fixture:c5"},"CUSTOMER_OR_CONSENT_UNAVAILABLE"),
                ({"worker":"fixture:trainee"},"SPECIALIST_NOT_QUALIFIED"),
                ({"service":"fixture:unknown"},"SERVICE_UNAVAILABLE"),
                ({"start_minute":705},"OUTSIDE_AVAILABLE_SHIFT"),
                ({"start_minute":True},"INVALID_FIXTURE_SLOT")):
            with self.subTest(edits=edits), self.assertRaisesRegex(s.Denied,reason):
                self.book(slot=replace(FIRST,**edits))
        self.assertFalse(self.lab.calendar(DESK,A))

    def test_withdrawal_hides_records_and_denies_replay(self):
        self.book()
        self.assertEqual(self.lab.withdraw_consent(DESK,A,FIRST.client),2)
        self.lab=s.FixtureCalendar(self.path)
        self.assertEqual(self.lab.calendar(DESK,A),[])
        for op in (self.book,lambda:self.lab.client_history(DESK,A,FIRST.client)):
            with self.assertRaisesRegex(s.Denied,"CUSTOMER_OR_CONSENT_UNAVAILABLE"):
                op()

    def test_move_cancel_and_replay_record_truthful_history(self):
        first=self.book()
        new=self.lab.move(DESK,A,"fixture:m1",first["appointment_id"],replace(FIRST,start_minute=570))
        self.assertNotEqual(new["appointment_id"],first["appointment_id"])
        self.assertEqual(new["replaces"],first["appointment_id"])
        self.assertEqual(self.lab.calendar(DESK,A),[new])
        cancelled=self.lab.cancel(DESK,A,"fixture:x1",new["appointment_id"])
        self.assertEqual(self.lab.cancel(DESK,A,"fixture:x1",new["appointment_id"]),cancelled)
        self.assertEqual(self.lab.calendar(DESK,A),[])
        with self.assertRaisesRegex(s.Denied,"APPOINTMENT_CHANGED_SINCE_RECEIPT"):
            self.book()
        with self.assertRaisesRegex(s.Denied,"APPOINTMENT_CHANGED_SINCE_RECEIPT"):
            self.lab.move(DESK,A,"fixture:m1",first["appointment_id"],replace(FIRST,start_minute=570))
        self.assertEqual(self.lab.client_history(DESK,A,FIRST.client),[first,new,cancelled])

    def test_conflicting_move_leaves_original_unchanged(self):
        first=self.book()
        other=self.book("fixture:r2",replace(FIRST,start_minute=570,client="fixture:c2"))
        with self.assertRaisesRegex(s.Denied,"SPECIALIST_TIME_CONFLICT"):
            self.lab.move(DESK,A,"fixture:m1",first["appointment_id"],replace(FIRST,start_minute=570))
        self.assertEqual(self.lab.calendar(DESK,A),[first,other])

    def test_failed_receipt_write_cannot_confirm_appointment(self):
        with sqlite3.connect(self.path) as con:
            con.execute("CREATE TRIGGER pause_fixture BEFORE INSERT ON receipts "
                        "BEGIN SELECT RAISE(ABORT, 'fixture receipt failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.book()
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM appointments").fetchone(),(0,))
            con.execute("DROP TRIGGER pause_fixture")
        self.assertEqual(self.book()["state"],"FIXTURE_CONFIRMED")

    def test_process_exit_before_commit_leaves_neither_appointment_nor_receipt(self):
        code = """
import os,sys
from experiments.phase10_salon import scheduling as s
class StopBeforeCommit(s.FixtureCalendar):
    def _apply(self,*a):
        super()._apply(*a)
        os._exit(23)
lab=StopBeforeCommit(sys.argv[1])
lab.book('fixture:desk',s.TEHRAN,'fixture:r1',
         s.Slot('fixture:c1','fixture:s1','fixture:haircut',540))
"""
        outcome=subprocess.run([sys.executable,"-c",code,str(self.path)],check=False)
        self.assertEqual(outcome.returncode,23)
        self.lab=s.FixtureCalendar(self.path)
        self.assertEqual(self.lab.calendar(DESK,A),[])
        self.assertEqual(self.lab.client_history(DESK,A,FIRST.client),[])
        self.assertEqual(self.book()["state"],"FIXTURE_CONFIRMED")

    def test_concurrent_workers_accept_at_most_one_overlapping_appointment(self):
        barrier=Barrier(2,timeout=5)
        def run(i):
            barrier.wait()
            try:
                return self.book(f"fixture:race-{i}",replace(FIRST,client=f"fixture:c{i}"))["state"]
            except s.Denied as exc:
                return str(exc)
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(run,[1,2])),
                                  ["FIXTURE_CONFIRMED","SPECIALIST_TIME_CONFLICT"])
        self.assertEqual(len(self.lab.calendar(DESK,A)),1)

    def test_concurrent_identical_retries_share_single_receipt(self):
        barrier=Barrier(2,timeout=5)
        def run(_):
            barrier.wait()
            return self.book()
        with ThreadPoolExecutor(2) as pool:
            a,b=pool.map(run,[1,2])
        self.assertEqual(a,b)
        self.assertEqual(self.lab.calendar(DESK,A),[a])

    def test_calendar_does_not_confirm_a_row_without_receipt(self):
        with sqlite3.connect(self.path) as con:
            con.execute("INSERT INTO appointments VALUES (?,?,?,?,?,?,?,?,?)",
                        ("fx-appt-no-receipt",*A,FIRST.client,FIRST.worker,FIRST.service,
                         540,570,"FIXTURE_CONFIRMED"))
        self.assertEqual(self.lab.calendar(DESK,A),[])
        self.assertEqual(self.lab.client_history(DESK,A,FIRST.client),[])
