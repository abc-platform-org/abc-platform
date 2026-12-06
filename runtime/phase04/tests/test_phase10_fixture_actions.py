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
from experiments.phase10_salon.internal_action import FixtureActions

DESK, OWNER = "fixture:desk","fixture:manager"
A, B = s.TEHRAN, s.OTHER
SLOT = s.Slot("fixture:c1","fixture:s1","fixture:haircut",540)


class FixtureActionTests(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)/"fixture.sqlite"
        self.book = s.FixtureCalendar(self.path)
        self.action = FixtureActions(self.book)
        self.appt = self.book.book(DESK,A,"fixture:book",SLOT)["appointment_id"]
        self.p = self.action.propose(DESK,A,self.appt)
        self.args = self.p["proposal"],self.p["proposal_sha256"]

    def approve(self, approve=True):
        return self.action.decide(OWNER,A,*self.args,"fixture:decide",approve=approve)

    def execute(self):
        return self.action.execute(OWNER,A,*self.args,"fixture:execute")

    def test_proposal_and_approval_are_not_execution_and_receipts_are_linked(self):
        self.assertEqual(self.p["state"],"PROPOSED")
        self.assertEqual(self.action.propose(DESK,A,self.appt),self.p)
        self.assertEqual(self.action.active_task_count(OWNER,A),0)
        a = self.approve()
        self.assertEqual(self.approve(),a)
        self.assertEqual(self.action.active_task_count(OWNER,A),0)
        doc = self.execute()
        self.assertEqual(doc["approval_receipt_sha256"],a["receipt_sha256"])
        self.assertFalse(doc["external_effect"])
        self.assertFalse(doc["live_execution_authorized"])
        self.assertEqual(doc["receipt_sha256"],s.digest({k:v for k,v in doc.items() if k!="receipt_sha256"}))
        self.assertEqual(self.action.active_task_count(OWNER,A),1)

    def test_unapproved_and_explicitly_rejected_proposal_never_executes(self):
        with self.assertRaisesRegex(s.Denied,"CURRENT_MANAGER_APPROVAL_REQUIRED"):
            self.execute()
        self.assertEqual(self.approve(False)["step"],"REJECTED")
        with self.assertRaisesRegex(s.Denied,"CURRENT_MANAGER_APPROVAL_REQUIRED"):
            self.execute()
        self.assertEqual(self.action.active_task_count(OWNER,A),0)

    def test_actor_scope_proposal_and_action_kind_are_checked(self):
        with self.assertRaisesRegex(s.Denied,"SCOPED_MANAGER_REQUIRED"):
            self.action.decide(DESK,A,*self.args,"fixture:decide",approve=True)
        with self.assertRaisesRegex(s.Denied,"SCOPED_MANAGER_REQUIRED"):
            self.action.active_task_count("fixture:other-manager",A)
        with self.assertRaisesRegex(s.Denied,"STALE_OR_OUT_OF_SCOPE_PROPOSAL"):
            self.action.execute("fixture:other-manager",B,*self.args,"fixture:exec")
        with self.assertRaisesRegex(s.Denied,"STALE_OR_OUT_OF_SCOPE_PROPOSAL"):
            self.action.decide(OWNER,A,self.args[0],"0"*64,"fixture:decide",approve=True)
        with self.assertRaisesRegex(s.Denied,"ONLY_INTERNAL_FIXTURE_ACTION"):
            self.action.propose(DESK,A,self.appt,kind="MESSAGE")

    def test_move_cancel_or_revoked_consent_invalidates_approval(self):
        for change in ("move","cancel","revoke"):
            with self.subTest(change=change):
                self.setUp()
                self.approve()
                if change=="move":
                    self.book.move(DESK,A,"fixture:move",self.appt,replace(SLOT,start_minute=570))
                elif change=="cancel":
                    self.book.cancel(DESK,A,"fixture:cancel",self.appt)
                else:
                    self.book.withdraw_consent(DESK,A,SLOT.client)
                with self.assertRaisesRegex(s.Denied,"APPOINTMENT_OR_CONSENT_STALE"):
                    self.execute()
                self.assertEqual(self.action.active_task_count(OWNER,A),0)

    def test_retry_reopen_and_concurrent_retry_remain_exactly_once(self):
        self.approve()
        barrier=Barrier(2,timeout=5)
        def run(_):
            barrier.wait()
            return self.execute()
        with ThreadPoolExecutor(2) as pool:
            a,b=pool.map(run,[0,1])
        self.assertEqual(a,b)
        self.action=FixtureActions(s.FixtureCalendar(self.path))
        self.assertEqual(self.execute(),a)
        with self.assertRaisesRegex(s.Denied,"CURRENT_MANAGER_APPROVAL_REQUIRED"):
            self.action.execute(OWNER,A,*self.args,"fixture:different")
        self.assertEqual(self.action.active_task_count(OWNER,A),1)

    def test_idempotency_key_cannot_confirm_another_transition(self):
        self.approve()
        with self.assertRaisesRegex(s.Denied,"ACTION_IDEMPOTENCY_CONFLICT"):
            self.action.execute(OWNER,A,*self.args,"fixture:decide")

    def test_reverse_keeps_trace_and_blocks_old_execution_replay(self):
        self.approve()
        self.execute()
        r=self.action.reverse(OWNER,A,*self.args,"fixture:reverse")
        self.assertEqual(self.action.reverse(OWNER,A,*self.args,"fixture:reverse"),r)
        self.assertEqual(self.action.active_task_count(OWNER,A),0)
        self.assertEqual(self.book.calendar(DESK,A)[0]["appointment_id"],self.appt)
        with self.assertRaisesRegex(s.Denied,"TASK_NO_LONGER_ACTIVE"):
            self.execute()

    def test_failed_receipt_insert_rolls_back_task_and_state(self):
        self.approve()
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TRIGGER fail_fixture_log BEFORE INSERT ON fixture_action_log "
                       "WHEN new.step='DONE' BEGIN SELECT RAISE(ABORT,'fixture write failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.execute()
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM fixture_followups").fetchone(),(0,))
            self.assertEqual(db.execute("SELECT state FROM fixture_proposals").fetchone(),("APPROVED",))
            db.execute("DROP TRIGGER fail_fixture_log")
        self.assertEqual(self.execute()["step"],"DONE")

    def test_process_exit_after_receipt_insert_but_before_commit_is_safe(self):
        self.approve()
        code = """
import sys,os
from experiments.phase10_salon.scheduling import FixtureCalendar,TEHRAN
from experiments.phase10_salon.internal_action import FixtureActions
class Stop(FixtureActions):
    @staticmethod
    def _save(*a,**kw):
        FixtureActions._save(*a,**kw)
        os._exit(23)
Stop(FixtureCalendar(sys.argv[1])).execute('fixture:manager',TEHRAN,*sys.argv[2:],'fixture:execute')
"""
        r=subprocess.run([sys.executable,"-c",code,str(self.path),*self.args],check=False)
        self.assertEqual(r.returncode,23)
        self.assertEqual(self.action.active_task_count(OWNER,A),0)
        self.assertEqual(self.execute()["step"],"DONE")
        self.assertEqual(self.action.active_task_count(OWNER,A),1)

    def test_stale_existing_task_hidden_but_can_be_reversed_for_cleanup(self):
        self.approve()
        self.execute()
        self.book.withdraw_consent(DESK,A,SLOT.client)
        self.assertEqual(self.action.active_task_count(OWNER,A),0)
        with self.assertRaisesRegex(s.Denied,"APPOINTMENT_OR_CONSENT_STALE"):
            self.execute()
        self.assertEqual(self.action.reverse(OWNER,A,*self.args,"fixture:reverse")["step"],"REVERSED")
