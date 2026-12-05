"""Full *review-only* fixture from real answers to ENG06's blocked receipt.

An explicit disposable administrator operation is required between ENG05 and
ENG06. It is not canonical v3 dispatch, signed professional knowledge, or the
positive GATE_P2 decision. No production module is changed by this test.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import subprocess
import sys
import time
import unittest
import uuid

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from cryptography.hazmat.primitives.asymmetric import rsa

from abc_foundation.eng06_review_worker import SyntheticEng06ReviewWorker
from abc_foundation.pg_store import PostgresStore
from abc_foundation.store import DomainError

import test_eng03_durable_pipeline as upstream
import test_phase04_public_entry_recovery as public


ENG06_CHILD_FAULT = """
import json, os
from abc_foundation.pg_store import PostgresStore
from abc_foundation.eng06_review_worker import SyntheticEng06ReviewWorker
w = SyntheticEng06ReviewWorker(
    store=PostgresStore(os.environ["ABC_TEST_PG_ENG06_LOGIN_DSN"]),
    consumer_id=os.environ["ABC_ENG06_CI_CONSUMER"],
)
claim = w.claim(seconds=2)
if not claim:
    raise RuntimeError("process did not acquire its scoped fixture job")
# Prepare the review result but terminate the OS process before writing it.
w.decide_blocked(claim)
print(json.dumps(claim), flush=True)
os._exit(27)
"""


def signed_entry_lane():
    class SignedEntryLane(upstream.ENG03PipelineTests):
        def _create_fixture_session(self, marker):
            self.client = public.PublicEntryRecovery()
            self.client.app = upstream.APP
            self.client.issuer = upstream.ISS
            self.client.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            self.payload = {"branch_id": self.branch, "service_id": "synthetic:hair-color",
                            "scope": "IN_SALON_SHARED_SCREEN"}
            self.intent = "issue82-http-" + marker
            with self.client.serve() as api:
                status, self.created = self.client.call(
                    api, public.ENDPOINT, self.subject, body=self.payload, intent=self.intent)
                self.assertEqual(status, 200)
                self.assertEqual(self.created["tenant_id"], self.tenant)
            return self.created["session_id"]
    return SignedEntryLane()

WORKER_DSN = os.getenv("ABC_TEST_PG_ENG06_LOGIN_DSN")


@unittest.skipUnless(
    os.getenv("ABC_ENV") == "LOCAL_INTEGRATION_ONLY" and WORKER_DSN
    and all((upstream.ADMIN, upstream.APP, upstream.ORCH, upstream.ANSWER,
             upstream.ENG03, upstream.PIPELINE)), "disposable PostgreSQL required")
class CorrelatedEng06HoldTests(unittest.TestCase):
    def setUp(self):
        self.assert_fixture_database(upstream.ADMIN)
        self.assert_fixture_database(WORKER_DSN)
        for env in ("ABC_TEST_PG_DSN","ABC_TEST_PG_ORCHESTRATOR_DSN",
                    "ABC_TEST_PG_ANSWER_WORKER_DSN","ABC_TEST_PG_ENG03_DSN",
                    "ABC_TEST_PG_PIPELINE_DSN","ABC_TEST_PG_ENG04_LOGIN_DSN",
                    "ABC_TEST_PG_ENG05_LOGIN_DSN"):
            self.assert_fixture_database(os.environ[env])
        self.lane = signed_entry_lane()
        self.addCleanup(self.lane.doCleanups)
        self.lane.setUp()
        # ENG01 signs the creation event with session_id as its correlation.
        # Reuse that exact value for the fixture answer lane instead of
        # starting a second trace at ENG02.
        self.correlation = self.lane.sid
        self.link, _ = self.lane._verified_eng05_queue(
            correlation_id=self.correlation, separate_process=True)
        self.handoff = self.link["candidate"]["message"]["handoff_id"]
        state = self.child("05")
        self.assertEqual(state["status"],"ACKED_REVIEW_ONLY")
        self.assertFalse(state["eng05_to_eng06_dispatched"])
        self.worker = SyntheticEng06ReviewWorker(
            store=PostgresStore(WORKER_DSN), consumer_id=self.lane.consumer)
        self.assert_hold(expected_jobs=0,expected_results=0)
        with psycopg.connect(upstream.ADMIN,connect_timeout=4) as con:
            con.execute("""INSERT INTO abc.eng06_ci_worker_bindings
                 (login_name,consumer_id,tenant_id,active)
                 VALUES('abc_eng06_ci_login',%s,%s,true)
                 ON CONFLICT(login_name) DO UPDATE SET consumer_id=EXCLUDED.consumer_id,
                   tenant_id=EXCLUDED.tenant_id,active=true""",
                 (self.lane.consumer,self.lane.tenant))
        self.assertEqual(self.child("06")["status"],"NO_REVIEW_JOB")

    def assert_fixture_database(self, dsn):
        cfg = conninfo_to_dict(dsn)
        self.assertEqual(cfg.get("dbname"),"abc_phase04_ci")
        self.assertIn(cfg.get("host"),("localhost","127.0.0.1","::1"))

    def child(self, stage):
        proc = subprocess.run([sys.executable,"-m",
            "abc_foundation.eng"+stage+"_review_worker"],
            env={**os.environ,f"ABC_ENG{stage}_CI_CONSUMER":self.lane.consumer},
            capture_output=True,text=True,timeout=20)
        self.assertEqual(proc.returncode,0,proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["engine_id"],"ENG-"+stage)
        return result

    def seed_explicit_review(self):
        with psycopg.connect(upstream.ADMIN,connect_timeout=4) as con:
            # Seed only the exact immutable artifact from the actual fixture
            # lane, not a fresh professional source or a fabricated decision.
            inserted = con.execute("""INSERT INTO abc.eng06_ci_jobs(
                upstream_handoff,consumer_id,tenant_id,branch_id,session_id,state_version)
                SELECT s.handoff_id,s.consumer_id,s.tenant_id,s.branch_id,s.session_id,s.state_version
                FROM abc.eng19_synthetic_jobs s
                JOIN abc.eng19_review_inbox i ON i.handoff_id=s.handoff_id
                 AND i.session_id=s.session_id AND i.state_version=s.state_version
                 AND i.tenant_id=s.tenant_id AND i.branch_id=s.branch_id
                 AND i.from_engine='ENG-04' AND i.to_engine='ENG-05'
                JOIN abc.eng05_ci_source_receipts p ON p.handoff_id=s.handoff_id
                 AND p.tenant_id=s.tenant_id AND p.consumer_id=s.consumer_id
                JOIN abc.eng19_synthetic_results r ON r.handoff_id=s.handoff_id
                 AND r.engine_id='ENG-05' AND r.consumer_id=s.consumer_id
                 AND r.output_sha256=p.eng05_result_sha256 AND r.source_sha256=s.source_sha256
                JOIN abc.eng04_ci_results a ON a.job_id=p.eng04_job_id
                 AND a.output_sha256=s.source_sha256 AND a.output_bytes=s.source_bytes
                 AND a.source_manifest_sha256=p.eng03_manifest_sha256
                JOIN abc.eng19_synthetic_outbox o ON o.handoff_id=s.handoff_id
                 AND o.from_engine='ENG-05' AND o.to_engine='ENG-06'
                 AND o.artifact_sha256=r.output_sha256 AND o.status='BLOCKED_PENDING_AUTHORITY'
                WHERE s.handoff_id=%s AND s.session_id=%s AND i.correlation_id=%s
                 AND s.consumer_id=%s AND s.status='ACKED' AND p.status='BLOCKED_PENDING_AUTHORITY'
                 AND encode(sha256(r.output_bytes),'hex')=r.output_sha256
                 AND encode(sha256(a.output_bytes),'hex')=a.output_sha256
                RETURNING upstream_handoff::text""",
                (self.handoff,self.lane.sid,self.correlation,self.lane.consumer)).fetchone()
        self.assertEqual(inserted,(self.handoff,))

    def assert_hold(self, *, expected_jobs, expected_results):
        with psycopg.connect(upstream.ADMIN,connect_timeout=4) as con:
            row=con.execute("""SELECT o.status,
                (SELECT count(*) FROM abc.eng06_ci_jobs WHERE upstream_handoff=o.handoff_id),
                (SELECT count(*) FROM abc.eng06_ci_results WHERE upstream_handoff=o.handoff_id),
                (SELECT count(*) FROM abc.eng19_review_inbox
                  WHERE session_id=%s AND to_engine IN ('ENG-06','ENG-07'))
                FROM abc.eng19_synthetic_outbox o WHERE o.handoff_id=%s""",
                (self.lane.sid,self.handoff)).fetchone()
        self.assertEqual(row,("BLOCKED_PENDING_AUTHORITY",expected_jobs,expected_results,0))

    def assert_entry_to_review_trace(self, *, final_count):
        """Bind the signed API receipt to actual persisted artifacts on every edge."""
        from abc_foundation.eng03_executor import _json_digest
        from abc_foundation.eng19_review_consumer import _canonical_sha

        scope=(self.lane.tenant,self.lane.branch,self.lane.sid)
        with psycopg.connect(upstream.ADMIN, connect_timeout=4, row_factory=dict_row) as con:
            entry=con.execute("""SELECT a.request_key,a.event_id::text,o.event_json
                 FROM abc.eng01_create_audit a JOIN abc.outbox o ON o.event_id=a.event_id
                 WHERE a.tenant_id=%s AND a.branch_id=%s AND a.session_id=%s""", scope).fetchall()
            self.assertEqual(len(entry),1)
            evt=entry[0]["event_json"]
            self.assertEqual((entry[0]["request_key"],entry[0]["event_id"]),
                             (self.lane.intent,self.lane.created["last_event_id"]))
            self.assertEqual((evt["producer_engine_id"],evt["event_type"],
                              evt["aggregate_version"],evt["correlation_id"]),
                             ("ENG-01","SESSION_CREATED",0,self.correlation))
            self.assertEqual((evt["tenant_id"],evt["branch_id"],evt["session_id"]),scope)
            answers=con.execute("""SELECT a.aggregate_version,a.question_id,a.answer_id::text,
                 e.evidence_id::text,e.evidence_json,trim(e.evidence_digest) AS digest,
                 o.event_json,p.decision_id::text
              FROM abc.eng02_answers a
              JOIN abc.eng14_policy_audit p ON p.decision_id=a.policy_decision_id
                   AND p.session_id=a.session_id AND p.tenant_id=a.tenant_id
                   AND p.branch_id=a.branch_id AND p.aggregate_version=a.aggregate_version
                   AND p.scope='QUESTION' AND p.decision='ALLOW'
              JOIN abc.eng03_evidence_ledger e ON e.source_answer_id=a.answer_id
                   AND e.session_id=a.session_id AND e.tenant_id=a.tenant_id
                   AND e.branch_id=a.branch_id AND e.aggregate_version=a.aggregate_version
                   AND e.policy_decision_id=p.decision_id
              JOIN abc.eng03_input_jobs j ON j.job_id=e.source_job_id
                   AND j.consumer_id=e.consumer_id AND j.source_event_id=e.source_event_id
                   AND j.status='ACKED'
              JOIN abc.outbox o ON o.event_id=e.source_event_id
                   AND o.aggregate_id=a.session_id AND o.aggregate_version=a.aggregate_version
              WHERE a.tenant_id=%s AND a.branch_id=%s AND a.session_id=%s
                   AND e.consumer_id=%s ORDER BY a.aggregate_version""",
                                (*scope,self.lane.consumer)).fetchall()
            self.assertEqual([a["aggregate_version"] for a in answers],[1,2,3,4])
            self.assertEqual(len({a["decision_id"] for a in answers}),4)
            for a in answers:
                o=a["event_json"]
                self.assertEqual((o["tenant_id"],o["branch_id"],o["session_id"]),scope)
                self.assertEqual((o["correlation_id"],o["producer_engine_id"],
                                  o["event_type"],o["payload"]["answer_id"]),
                                 (self.correlation,"ENG-02","ANSWER_RECORDED",a["answer_id"]))
                self.assertEqual(_json_digest(a["evidence_json"]),a["digest"])
            manifest=hashlib.sha256("|".join(sorted(f'{a["evidence_id"]}:{a["digest"]}'
                                                  for a in answers)).encode()).hexdigest()
            middle=con.execute("""SELECT i.correlation_id::text,i.message_sha256,
                  e4.source_manifest_sha256,e4.output_sha256 AS analysis_hash,
                  e4.output_bytes AS analysis,p.eng05_result_sha256 AS knowledge_hash,
                  e5.output_bytes AS knowledge,h.artifact_sha256,
                  h.status,h.from_engine,h.to_engine
              FROM abc.eng19_review_inbox i
              JOIN abc.eng05_ci_source_receipts p ON p.handoff_id=i.handoff_id
              JOIN abc.eng04_ci_results e4 ON e4.job_id=p.eng04_job_id
              JOIN abc.eng19_synthetic_results e5 ON e5.handoff_id=i.handoff_id
              JOIN abc.eng19_synthetic_outbox h ON h.handoff_id=i.handoff_id
              WHERE i.handoff_id=%s AND i.session_id=%s AND i.tenant_id=%s
                AND i.branch_id=%s AND i.state_version=4
                AND i.from_engine='ENG-04' AND i.to_engine='ENG-05'""",
                                (self.handoff,self.lane.sid,self.lane.tenant,self.lane.branch)).fetchone()
            self.assertIsNotNone(middle)
            self.assertEqual((middle["correlation_id"],middle["message_sha256"],
                              middle["source_manifest_sha256"]),
                             (self.correlation,_canonical_sha(self.link["candidate"]["message"]),manifest))
            self.assertEqual(hashlib.sha256(middle["analysis"]).hexdigest(),middle["analysis_hash"])
            self.assertEqual(hashlib.sha256(middle["knowledge"]).hexdigest(),middle["knowledge_hash"])
            self.assertEqual((middle["artifact_sha256"],middle["status"],
                              middle["from_engine"],middle["to_engine"]),
                             (middle["knowledge_hash"],"BLOCKED_PENDING_AUTHORITY","ENG-05","ENG-06"))
            final=con.execute("""SELECT j.state_version,r.analysis_sha256,r.knowledge_sha256,
                    r.output_sha256,r.output_bytes,r.status
                 FROM abc.eng06_ci_results r JOIN abc.eng06_ci_jobs j USING(upstream_handoff)
                 WHERE r.upstream_handoff=%s AND j.session_id=%s AND j.tenant_id=%s
                   AND j.branch_id=%s AND r.engine_id='ENG-06'""",
                               (self.handoff,self.lane.sid,self.lane.tenant,self.lane.branch)).fetchall()
        self.assertEqual(len(final),final_count)
        for r in final:
            self.assertEqual((r["state_version"],r["analysis_sha256"],r["knowledge_sha256"],r["status"]),
                             (4,middle["analysis_hash"],middle["knowledge_hash"],"BLOCKED_PROFESSIONAL_SOURCE"))
            self.assertEqual(hashlib.sha256(r["output_bytes"]).hexdigest(),r["output_sha256"])
            self.assertEqual(json.loads(r["output_bytes"])["decision"]["candidates"],[])

    def test_existing_artifact_yields_only_a_blocked_receipt_in_a_separate_process(self):
        self.seed_explicit_review()
        receipt = self.child("06")
        self.assertEqual(receipt["status"],"ACKED_BLOCKED_REVIEW_ONLY")
        self.assertFalse(receipt["downstream_dispatched"])
        self.assertFalse(receipt["customer_release_approved"])
        self.assertEqual(self.child("06")["status"],"NO_REVIEW_JOB")
        with psycopg.connect(upstream.ADMIN,connect_timeout=4,row_factory=dict_row) as con:
            row=con.execute("""SELECT j.status AS job_status,j.attempts,j.session_id::text,
                 j.state_version,r.status,r.analysis_sha256,r.knowledge_sha256,
                 r.output_sha256,r.output_bytes,i.correlation_id::text,
                 p.eng04_artifact_sha256,p.eng05_result_sha256
                 FROM abc.eng06_ci_jobs j JOIN abc.eng06_ci_results r USING(upstream_handoff)
                 JOIN abc.eng19_review_inbox i ON i.handoff_id=j.upstream_handoff
                 JOIN abc.eng05_ci_source_receipts p ON p.handoff_id=i.handoff_id
                 WHERE j.upstream_handoff=%s""",(self.handoff,)).fetchone()
        self.assertEqual((row["job_status"],row["attempts"],row["status"]),
                         ("ACKED",1,"BLOCKED_PROFESSIONAL_SOURCE"))
        self.assertEqual((row["session_id"],row["state_version"],row["correlation_id"]),
                         (self.lane.sid,4,self.correlation))
        self.assertEqual(row["analysis_sha256"],row["eng04_artifact_sha256"])
        self.assertEqual(row["knowledge_sha256"],row["eng05_result_sha256"])
        self.assertEqual(hashlib.sha256(row["output_bytes"]).hexdigest(),row["output_sha256"])
        payload=json.loads(row["output_bytes"])
        self.assertEqual(payload["decision"]["session_id"],self.lane.sid)
        self.assertEqual(payload["decision"]["candidates"],[])
        self.assertFalse(payload["downstream_dispatch_authorized"])
        self.assertFalse(payload["customer_release_approved"])
        self.assert_hold(expected_jobs=1,expected_results=1)

    def test_same_chain_withdrawal_after_claim_blocks_commit(self):
        self.seed_explicit_review()
        claim=self.worker.claim()
        self.assertIsNotNone(claim)
        output=self.worker.decide_blocked(claim)
        with psycopg.connect(upstream.ADMIN,connect_timeout=4) as con:
            con.execute("""UPDATE abc.consent_evidence SET status='WITHDRAWN',
                revoked_at=clock_timestamp() WHERE consent_id=%s""",(self.link["consent_id"],))
        with self.assertRaises(DomainError) as denied:
            self.worker.ack(claim,output)
        self.assertEqual(denied.exception.code,"eng06_ack_fenced_or_denied")
        self.assert_hold(expected_jobs=1,expected_results=0)

    def test_same_chain_new_checkpoint_after_claim_blocks_commit(self):
        self.seed_explicit_review()
        claim=self.worker.claim()
        self.assertIsNotNone(claim)
        output=self.worker.decide_blocked(claim)
        checkpoint=PostgresStore(upstream.APP).checkpoint_command(
            self.lane.human,self.lane.sid,"pause",4,"issue82-new-checkpoint")
        self.assertEqual((checkpoint["state"],checkpoint["state_version"]),("PAUSED",5))
        with self.assertRaises(DomainError) as denied:
            self.worker.ack(claim,output)
        self.assertEqual(denied.exception.code,"eng06_ack_fenced_or_denied")
        self.assert_hold(expected_jobs=1,expected_results=0)

    def crash_before_ack(self):
        proc = subprocess.run(
            [sys.executable, "-c", ENG06_CHILD_FAULT],
            env={**os.environ, "ABC_ENG06_CI_CONSUMER": self.lane.consumer},
            capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 27, proc.stderr)
        claim = json.loads(proc.stdout)
        self.assertEqual(claim["upstream_handoff"], self.handoff)
        self.assert_hold(expected_jobs=1, expected_results=0)
        return claim

    def wait_for_real_expiry(self):
        deadline = time.monotonic() + 8
        with psycopg.connect(upstream.ADMIN, connect_timeout=4, autocommit=True) as con:
            while time.monotonic() < deadline:
                row = con.execute(
                    """SELECT lease_until < clock_timestamp() FROM abc.eng06_ci_jobs
                       WHERE upstream_handoff=%s AND status='LEASED'""",
                    (self.handoff,)).fetchone()
                if row == (True,):
                    return
                time.sleep(0.05)
        self.fail("fixture lease did not expire naturally")

    def test_signed_entry_worker_crash_and_competing_recovery_commit_exactly_once(self):
        self.seed_explicit_review()
        claim = self.crash_before_ack()
        self.wait_for_real_expiry()
        # These are independent processes with distinct DB connections.
        with ThreadPoolExecutor(max_workers=3) as executor:
            outcomes = list(executor.map(lambda _: self.child("06"), range(3)))
        self.assertEqual(Counter(result["status"] for result in outcomes),
                         {"ACKED_BLOCKED_REVIEW_ONLY": 1, "NO_REVIEW_JOB": 2})
        with self.assertRaises(DomainError) as stale:
            self.worker.ack(claim, self.worker.decide_blocked(claim))
        self.assertEqual(stale.exception.code, "eng06_ack_fenced_or_denied")
        self.assert_hold(expected_jobs=1, expected_results=1)
        with psycopg.connect(upstream.ADMIN, connect_timeout=4) as con:
            row = con.execute("""SELECT j.status,j.attempts,r.status,r.output_bytes,r.output_sha256,
                   i.correlation_id::text FROM abc.eng06_ci_jobs j
                   JOIN abc.eng06_ci_results r USING(upstream_handoff)
                   JOIN abc.eng19_review_inbox i ON i.handoff_id=j.upstream_handoff
                   WHERE j.upstream_handoff=%s AND j.session_id=%s""",
                   (self.handoff,self.lane.sid)).fetchone()
        job_status, attempts, decision_status, payload, digest, cid = row
        self.assertEqual((job_status, attempts, decision_status, cid),
                         ("ACKED",2,"BLOCKED_PROFESSIONAL_SOURCE",self.correlation))
        self.assertEqual(hashlib.sha256(payload).hexdigest(), digest)
        self.assertEqual(json.loads(payload)["decision"]["session_id"], self.lane.sid)
        self.assert_entry_to_review_trace(final_count=1)
        path = public.ENDPOINT+"/"+self.lane.sid
        client = self.lane.client
        with client.serve() as api:
            status, snapshot = client.call(api, path, self.lane.subject)
            self.assertEqual((status,snapshot["session_id"],snapshot["state_version"]),
                             (200,self.lane.sid,4))
            self.assertEqual(client.call(api,path,None)[0], 401)
            self.assertEqual(client.call(api, public.ENDPOINT, self.lane.subject,
                body=self.lane.payload, intent=self.lane.intent), (200,self.lane.created))
            self.assertEqual(client.call(api,path,self.lane.subject), (200,snapshot))

    def test_withdrawal_during_worker_downtime_blocks_restarted_workers(self):
        self.seed_explicit_review()
        claim=self.crash_before_ack()
        with psycopg.connect(upstream.ADMIN,connect_timeout=4) as con:
            con.execute("""UPDATE abc.consent_evidence SET status='WITHDRAWN',
                revoked_at=clock_timestamp() WHERE consent_id=%s""",(self.link["consent_id"],))
        self.wait_for_real_expiry()
        with ThreadPoolExecutor(max_workers=3) as pool:
            outcomes=list(pool.map(lambda _:self.child("06")["status"],range(3)))
        self.assertEqual(outcomes,["NO_REVIEW_JOB"]*3)
        with self.assertRaises(DomainError) as denied:
            self.worker.ack(claim,self.worker.decide_blocked(claim))
        self.assertEqual(denied.exception.code,"eng06_ack_fenced_or_denied")
        self.assert_entry_to_review_trace(final_count=0)
        self.assert_hold(expected_jobs=1,expected_results=0)

    def test_new_checkpoint_during_worker_downtime_blocks_restarted_workers(self):
        self.seed_explicit_review()
        self.crash_before_ack()
        path="/_foundation/v0/consultations/"+self.lane.sid+"/pause"
        with self.lane.client.serve() as api:
            status,checkpoint=self.lane.client.call(
                api,path,self.lane.subject,body={},intent="issue82-downtime-pause",version=4)
        self.assertEqual((status,checkpoint["state"],checkpoint["state_version"]),(200,"PAUSED",5))
        self.wait_for_real_expiry()
        self.assertEqual(self.child("06")["status"],"NO_REVIEW_JOB")
        self.assert_entry_to_review_trace(final_count=0)
        self.assert_hold(expected_jobs=1,expected_results=0)

    def test_three_process_crashes_dead_letter_without_downstream_or_silent_redrive(self):
        self.seed_explicit_review()
        for _ in range(3):
            self.crash_before_ack()
            self.wait_for_real_expiry()
        self.assertEqual(self.child("06")["status"],"NO_REVIEW_JOB")
        self.assertEqual(self.child("06")["status"],"NO_REVIEW_JOB")
        self.assert_hold(expected_jobs=1,expected_results=0)
        with psycopg.connect(upstream.ADMIN,connect_timeout=4) as con:
            self.assertEqual(con.execute("""SELECT status,attempts,failure_code,lease_token,lease_until
                FROM abc.eng06_ci_jobs WHERE upstream_handoff=%s""",
                (self.handoff,)).fetchone(),("DLQ",3,"CI_LEASE_EXHAUSTED",None,None))
