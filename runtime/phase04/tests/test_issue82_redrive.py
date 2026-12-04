"""Two independently fenced faults and a one-time manual fixture re-drive."""
from concurrent.futures import ThreadPoolExecutor
import os
import unittest
import uuid

import psycopg

import issue82_redrive_fixture as operator
import test_issue82_eng06_correlated_boundary as lane
from run_issue82_local import ROLE_BY_DSN, require_local_dsns


@unittest.skipUnless(lane.WORKER_DSN and lane.upstream.ADMIN,
                     "disposable PostgreSQL required")
class Issue82RedriveTests(unittest.TestCase):
    def setUp(self):
        require_local_dsns()
        self.fixture = lane.CorrelatedEng06HoldTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.admin = lane.upstream.ADMIN
        operator.install_fixture(self.admin)
        self.addCleanup(operator.remove_fixture, self.admin)
        self.fixture.seed_explicit_review()
        self.request = dict(
            request_id=uuid.uuid4(), handoff=self.fixture.handoff,
            session=self.fixture.lane.sid, correlation=self.fixture.correlation,
            tenant=self.fixture.lane.tenant, branch=self.fixture.lane.branch, version=4,
        )
        for _ in range(3):
            self.expired_claim = self.fixture.crash_before_ack()
            self.fixture.wait_for_real_expiry()
        self.assertEqual(self.fixture.child("06")["status"], "NO_REVIEW_JOB")

    def dispatch(self, **overrides):
        return operator.redrive(self.admin, **(self.request | overrides))

    def audit_rows(self):
        with psycopg.connect(self.admin, connect_timeout=4) as con:
            return con.execute("""SELECT request_id,session_id,correlation_id,tenant_id,branch_id,
                previous_attempts,previous_failure,operator_login::text
                FROM abc.issue82_ci_redrive WHERE upstream_handoff=%s""",
                (self.fixture.handoff,)).fetchall()

    def test_exact_scope_racing_operator_retries_only_once(self):
        for changed in ({"tenant":"foreign-tenant"}, {"branch":"foreign-branch"},
                        {"version":3}, {"correlation":uuid.uuid4()}, {"session":uuid.uuid4()}):
            with self.subTest(changed=changed):
                self.assertFalse(self.dispatch(**changed))
        with self.assertRaises(ValueError):
            operator.redrive(lane.WORKER_DSN, **self.request)
        with psycopg.connect(lane.WORKER_DSN, connect_timeout=4) as con:
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                con.execute("SELECT request_id FROM abc.issue82_ci_redrive")

        with ThreadPoolExecutor(max_workers=3) as pool:
            outcomes = list(pool.map(lambda _:self.dispatch(), range(3)))
        self.assertEqual(sorted(outcomes), [False, False, True])
        self.assertEqual(self.audit_rows(), [(
            self.request["request_id"],uuid.UUID(self.request["session"]),
            uuid.UUID(self.request["correlation"]),self.request["tenant"],
            self.request["branch"],3,"CI_LEASE_EXHAUSTED","postgres",
        )])
        self.assertEqual(self.fixture.child("06")["status"], "ACKED_BLOCKED_REVIEW_ONLY")
        self.assertEqual(self.fixture.child("06")["status"], "NO_REVIEW_JOB")
        with self.assertRaises(lane.DomainError) as fenced:
            self.fixture.worker.ack(
                self.expired_claim,self.fixture.worker.decide_blocked(self.expired_claim))
        self.assertEqual(fenced.exception.code,"eng06_ack_fenced_or_denied")
        self.assertFalse(self.dispatch(request_id=uuid.uuid4()))
        self.fixture.assert_hold(expected_jobs=1,expected_results=1)

    def test_withdrawn_consent_keeps_job_in_dlq_and_writes_no_receipt(self):
        with psycopg.connect(self.admin, connect_timeout=4) as con:
            con.execute("""UPDATE abc.consent_evidence SET status='WITHDRAWN',
                revoked_at=clock_timestamp() WHERE consent_id=%s""", (self.fixture.link["consent_id"],))
        self.assertFalse(self.dispatch())
        self.assertEqual(self.audit_rows(), [])
        self.assertEqual(self.fixture.child("06")["status"], "NO_REVIEW_JOB")
        self.fixture.assert_hold(expected_jobs=1,expected_results=0)
        with psycopg.connect(self.admin, connect_timeout=4) as con:
            state = con.execute("""SELECT status, attempts FROM abc.eng06_ci_jobs
                WHERE upstream_handoff=%s""",(self.fixture.handoff,)).fetchone()
        self.assertEqual(state,("DLQ",3))

    def test_exhausted_second_budget_cannot_be_redriven_again(self):
        self.assertTrue(self.dispatch())
        for _ in range(3):
            self.fixture.crash_before_ack()
            self.fixture.wait_for_real_expiry()
        self.assertEqual(self.fixture.child("06")["status"], "NO_REVIEW_JOB")
        self.assertFalse(self.dispatch(request_id=uuid.uuid4()))
        self.assertEqual(len(self.audit_rows()), 1)
        self.fixture.assert_hold(expected_jobs=1,expected_results=0)
