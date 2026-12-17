"""Run explicitly against the disposable, UTF-8, loopback abc_phase04_resume_ci."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import json
import subprocess
import os
from pathlib import Path
import sys
import threading
import unittest
import uuid

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from cryptography.hazmat.primitives.asymmetric import rsa

from abc_foundation.http_api import create_oidc_pg_http_server
from abc_foundation.eng01_service_identity import WorkloadPrincipal
from abc_foundation.eng02_pg_outbox import PGENG02CommandWriter
from abc_foundation.oidc import OIDCVerifier, Principal
from abc_foundation.pg_store import PostgresStore
from abc_foundation.store import DomainError

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"tests"))
import test_phase04_public_entry_recovery as entry
from ci_pg_fixture import ROLE_BY_DSN, validate_fixture_env

ISSUER = "https://phase04-resume.example.test"
DATABASE = "abc_phase04_resume_ci"
WORKLOAD_ISSUER = "https://resume-fixture-eng02.example.test"


def fixture_dsn(key):
    # Admit only the same role-separated disposable credentials as Foundation.
    # The isolated clone is the only permitted database; no raw DSN is logged.
    scope = {}
    for suffix in ROLE_BY_DSN:
        name = "ABC_TEST_PG_" + suffix
        try:
            cfg = conninfo_to_dict(os.environ[name])
        except Exception:
            raise RuntimeError("missing isolated resume fixture identity") from None
        if cfg.get("dbname") != DATABASE or cfg.get("host") != "127.0.0.1":
            raise RuntimeError("must target the isolated resume fixture database")
        scope[name] = make_conninfo(**dict(cfg, dbname="abc_phase04_ci"))
    validate_fixture_env(dict(os.environ, **scope))
    if key not in scope:
        raise RuntimeError("unknown disposable resume identity")
    return os.environ[key]


class FixtureStore(PostgresStore):
    """Explicit experiment adapter. Imported by neither runtime nor staging."""
    def checkpoint_command(self, principal, session_id, action, expected_version, key):
        if action != "resume":
            return super().checkpoint_command(principal,session_id,action,expected_version,key)
        self._key(key)
        try:
            target = uuid.UUID(session_id)
        except ValueError:
            raise DomainError(404,"not_found") from None
        issuer, subject = self._principal(principal)
        with self._connect() as con:
            for row in self._memberships(con,principal):
                self._scope(con,issuer,subject,row["tenant_id"],row["branch_id"])
                try:
                    reply = con.execute("SELECT abc.resume_fixture(%s,%s,%s) AS payload",
                                        (target,expected_version,key)).fetchone()["payload"]
                except psycopg.errors.InsufficientPrivilege:
                    raise DomainError(403,"resume_authority_denied") from None
                except psycopg.errors.RaiseException:
                    raise DomainError(409,"resume_checkpoint_conflict") from None
                except (psycopg.errors.NumericValueOutOfRange, psycopg.errors.InvalidParameterValue):
                    raise DomainError(400,"invalid_resume_request") from None
                if reply is not None:
                    return reply
        raise DomainError(404,"not_found")


class ConsentResumeAcceptance(unittest.TestCase):
    call = entry.PublicEntryRecovery.call
    get_signing_key_from_jwt = entry.PublicEntryRecovery.get_signing_key_from_jwt

    def bearer(self, subject):
        import time
        import jwt
        now = int(time.time())
        return jwt.encode({"iss":ISSUER,"aud":"abc-api","sub":subject,
                           "iat":now,"nbf":now,"exp":now+90}, self.signer,
                          algorithm="RS256",headers={"kid":"recovery-fixture"})

    @classmethod
    def setUpClass(cls):
        cls.admin = fixture_dsn("ABC_TEST_PG_ADMIN_DSN")
        cls.app = fixture_dsn("ABC_TEST_PG_DSN")
        with psycopg.connect(cls.admin,connect_timeout=4,autocommit=True) as con:
            con.execute(Path(__file__).with_name("fixture.sql").read_text())

    @contextmanager
    def serve(self, store):
        verifier = OIDCVerifier(issuer=ISSUER,audience="abc-api",
                                jwks_uri=ISSUER+"/keys",jwks_client=self)
        with create_oidc_pg_http_server(store,verifier) as api:
            thread = threading.Thread(target=api.serve_forever,
                                      kwargs={"poll_interval":0.05},daemon=True)
            thread.start()
            try:
                yield "http://127.0.0.1:"+str(api.server_port)
            finally:
                api.shutdown()
                thread.join(5)
                self.assertFalse(thread.is_alive())

    def setUp(self):
        self.signer = rsa.generate_private_key(public_exponent=65537,key_size=2048)
        suffix = uuid.uuid4().hex
        self.t,self.b,self.u,self.c = ("resume-fixture-"+suffix,"resume-branch-"+suffix,
                                      "resume-specialist-"+suffix,"resume-client-"+suffix)
        self.cid = uuid.uuid4()
        with psycopg.connect(self.admin,connect_timeout=4) as con:
            con.execute("INSERT INTO abc.tenants VALUES (%s)",(self.t,))
            con.execute("INSERT INTO abc.branches VALUES (%s,%s)",(self.t,self.b))
            con.execute("""INSERT INTO abc.memberships
                (issuer,subject,tenant_id,branch_id,role,active,verified_qualification)
                VALUES (%s,%s,%s,%s,'SPECIALIST',true,true)""",(ISSUER,self.u,self.t,self.b))
        self.api_context = self.enterContext(ExitStack())
        self.mock = self.api_context.enter_context(self.serve(FixtureStore(self.app)))
        self.create_session()

    def create_session(self, *, pause=True):
        code,body = self.call(self.mock,"/v1/consultations",self.u,
            body={"scope":"IN_SALON_SHARED_SCREEN","branch_id":self.b,
                  "client_id":self.c,"service_id":"synthetic:hair-color"},
            intent="fixture-create-"+uuid.uuid4().hex)
        self.assertEqual(code,200,body)
        self.sid = body["session_id"]
        self.path = "/_foundation/v0/consultations/"+self.sid
        if pause:
            self.assertEqual(self.call(self.mock,self.path+"/pause",self.u,
                body={},intent="fixture-pause",version=0)[0],200)

    def consent(self, purposes=("AI_PROCESSING",), *, client=None, active=True):
        with psycopg.connect(self.admin,connect_timeout=4) as con:
            con.execute("""INSERT INTO abc.consent_evidence
                (consent_id,tenant_id,branch_id,session_id,client_id,status,
                 purpose,evidence_digest,disclosure_version,retention_policy_id)
                VALUES (%s,%s,%s,%s,%s,'PENDING_VERIFICATION',%s,%s,'fixture','fixture')""",
                (self.cid,self.t,self.b,self.sid,client or self.c,list(purposes),"f"*64))
            if active:
                con.execute("""UPDATE abc.consent_evidence SET status='ACTIVE',
                    verified_at=clock_timestamp(),valid_until=clock_timestamp()+interval '2 minutes'
                    WHERE consent_id=%s""",(self.cid,))

    def withdraw(self, con):
        con.execute("""UPDATE abc.consent_evidence SET status='WITHDRAWN',
                       revoked_at=clock_timestamp() WHERE consent_id=%s""",(self.cid,))

    def resume(self, key="fixture-resume", version=1, *, base=None):
        return self.call(base or self.mock,self.path+"/resume",self.u,
                         body={},intent=key,version=version)

    def facts(self):
        with psycopg.connect(self.admin,connect_timeout=4) as con:
            return con.execute("""SELECT s.state,s.state_version,s.checkpoint,
                (SELECT count(*) FROM abc.resume_fixture_receipt WHERE session_id=s.session_id),
                (SELECT count(*) FROM abc.outbox WHERE aggregate_id=s.session_id)
                FROM abc.sessions s WHERE s.session_id=%s""",(self.sid,)).fetchone()

    def answer_command(self, question, value, version):
        return {
            "command_id": str(uuid.uuid4()), "correlation_id": self.correlation,
            "session_id": self.sid, "tenant_id": self.t, "branch_id": self.b,
            "engine_id": "ENG-02", "contract_version": "1.0.0-draft",
            "profile_version": "synthetic-1.0.0", "question_id": question,
            "value": value, "answer_source": "CLIENT", "expected_state_version": version,
            "requested_at": datetime.now(timezone.utc).isoformat(),
        }

    def fresh_answer_process(self, *commands):
        # The process does not share Python objects, DB connections, or a cache
        # with the previous process. Only the fixture envelope is passed in.
        payload = {"subject": self.u, "token_id": self.token_id, "commands": commands}
        with subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--answer-worker"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as worker:
            try:
                out, err = worker.communicate(json.dumps(payload), timeout=15)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.communicate()
                raise
            self.assertEqual(worker.returncode, 0, err)
            result = json.loads(out)
            self.assertEqual(result["pid"], worker.pid)
        return result

    def answers(self):
        with psycopg.connect(self.admin, connect_timeout=4) as con:
            return con.execute("""SELECT question_id,value,answer_id,aggregate_version
                FROM abc.eng02_answers WHERE session_id=%s ORDER BY aggregate_version""",
                               (self.sid,)).fetchall()

    def answer_receipts(self):
        with psycopg.connect(self.admin, connect_timeout=4) as con:
            return con.execute("""SELECT count(*) FROM abc.eng02_command_receipts
                WHERE session_id=%s""", (self.sid,)).fetchone()[0]

    def handoff_checkpoint(self):
        # Use a new, unpaused session within the same synthetic authority.
        self.create_session(pause=False)
        self.consent()
        self.correlation = str(uuid.uuid4())
        self.token_id = str(uuid.uuid4())
        with psycopg.connect(self.admin, connect_timeout=4) as con:
            con.execute("""INSERT INTO abc.engine_workload_grants
                (issuer,service_subject,engine_id,tenant_id,branch_id,permission,active)
                VALUES(%s,'svc:abc-eng02','ENG-02',%s,%s,'ENG02_RECORD_ANSWER',true)""",
                        (WORKLOAD_ISSUER, self.t, self.b))
        before = self.fresh_answer_process(
            self.answer_command("synthetic:prior-treatment", "NO", 0),
            self.answer_command("synthetic:sensitivity", "NO", 1),
        )
        self.assertEqual([r.get("aggregate_version") for r in before["results"]], [1, 2])
        recorded = self.answers()
        self.assertEqual([(q,v) for q,v,_,_ in recorded],
                         [("synthetic:prior-treatment","NO"),("synthetic:sensitivity","NO")])
        self.assertEqual(self.call(self.mock, self.path+"/pause", self.u,
                                  body={}, intent="after-two-answers", version=2)[0], 200)
        self.assertEqual(self.facts(), ("PAUSED",3,"CREATED",0,3))
        self.api_context.close()
        return before["pid"], recorded

    def test_restart_resumes_same_session_and_accepts_exactly_one_next_answer(self):
        old_pid, recorded = self.handoff_checkpoint()
        with self.serve(FixtureStore(self.app)) as restarted:
            status, receipt = self.resume(version=3, base=restarted)
            self.assertEqual(status, 200)
            self.assertEqual((receipt["state"],receipt["state_version"]), ("CREATED",4))
            self.assertFalse(receipt["downstream_dispatch_authorized"])
            self.assertEqual(self.resume(version=3, base=restarted), (200,receipt))
            self.assertEqual(self.resume(key="stale-resume",version=1,base=restarted)[0], 409)
        self.assertEqual(self.answers(), recorded)
        wrong = self.answer_command("synthetic:maintenance", "LOW", 4)
        next_answer = self.answer_command("synthetic:desired-goal", "SUBTLE", 4)
        after = self.fresh_answer_process(wrong, next_answer, next_answer)
        self.assertNotEqual(after["pid"], old_pid)
        denied, accepted, retry = after["results"]
        self.assertEqual(denied, {"error":"question_order_or_duplicate_denied","status":409})
        self.assertEqual(accepted, retry)
        self.assertEqual((accepted["session_id"],accepted["aggregate_version"]), (self.sid,5))
        rows = self.answers()
        self.assertEqual(rows[:2], recorded)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[2][:2], ("synthetic:desired-goal","SUBTLE"))
        self.assertEqual(str(rows[2][2]), accepted["answer_id"])
        self.assertEqual(self.answer_receipts(), 3)
        self.assertEqual(self.facts(), ("CREATED",5,None,1,4))

    def test_restart_after_withdrawal_denies_resume_and_leaves_answers_intact(self):
        old_pid, recorded = self.handoff_checkpoint()
        with psycopg.connect(self.admin, connect_timeout=4) as con:
            self.withdraw(con)
        with self.serve(FixtureStore(self.app)) as restarted:
            code, body = self.resume(version=3, base=restarted)
            self.assertEqual((code,body["error"]), (403,"resume_authority_denied"))
        denied = self.fresh_answer_process(
            self.answer_command("synthetic:desired-goal", "SUBTLE", 3))
        self.assertNotEqual(denied["pid"], old_pid)
        self.assertEqual(denied["results"],
                         [{"error":"synthetic_active_session_required","status":409}])
        self.assertEqual(self.answers(), recorded)
        self.assertEqual(self.answer_receipts(), 2)
        self.assertEqual(self.facts(), ("PAUSED",3,"CREATED",0,3))

    def test_authorized_resume_and_exact_retry_once(self):
        self.consent()
        self.assertEqual(self.facts(),("PAUSED",1,"CREATED",0,1))
        code, receipt = self.resume()
        self.assertEqual((code,receipt["state"],receipt["state_version"]),(200,"CREATED",2))
        self.assertFalse(receipt["downstream_dispatch_authorized"])
        self.assertEqual(self.resume(),(200,receipt))
        self.assertEqual(self.resume(version=2)[0],409)
        self.assertEqual(self.facts(),("CREATED",2,None,1,1))

    def test_no_verified_consent(self):
        self.consent(active=False)
        self.assertEqual(self.resume()[0],403)
        self.assertEqual(self.facts(),("PAUSED",1,"CREATED",0,1))

    def test_wrong_purpose(self):
        self.consent(("CAPTURE",))
        self.assertEqual(self.resume()[0],403)
        self.assertEqual(self.facts(),("PAUSED",1,"CREATED",0,1))

    def test_wrong_client(self):
        self.consent(client="resume-client-other")
        self.assertEqual(self.resume()[0],403)
        self.assertEqual(self.facts(),("PAUSED",1,"CREATED",0,1))

    def test_withdrawn_consent_denies_replay_of_existing_receipt(self):
        self.consent()
        self.assertEqual(self.resume()[0],200)
        with psycopg.connect(self.admin,connect_timeout=4) as con:
            self.withdraw(con)
        self.assertEqual(self.resume()[0],403)
        self.assertEqual(self.facts(),("CREATED",2,None,1,1))

    def test_concurrent_withdrawal_that_commits_first_denies_resume(self):
        self.consent()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with psycopg.connect(self.admin,connect_timeout=4) as con:
                self.withdraw(con)
                started = threading.Event()
                def invoke():
                    started.set()
                    return self.resume()
                attempt = pool.submit(invoke)
                self.assertTrue(started.wait(2))
                # Wait for a real PostgreSQL lock wait, not elapsed wall time.
                import time
                deadline = time.monotonic()+2
                done = False
                while time.monotonic()<deadline:
                    con.execute("SELECT pg_stat_clear_snapshot()")
                    done = con.execute("""SELECT EXISTS(SELECT 1 FROM pg_stat_activity
                        WHERE pg_blocking_pids(pid) @> ARRAY[pg_backend_pid()]
                        AND query LIKE 'SELECT abc.resume_fixture(%')""").fetchone()[0]
                    if done:
                        break
                    time.sleep(0.02)
                self.assertTrue(done,"resume did not wait for withdrawal's row lock")
            self.assertEqual(attempt.result(timeout=5)[0],403)
        self.assertEqual(self.facts(),("PAUSED",1,"CREATED",0,1))

    def test_different_concurrent_intents_only_one_advances(self):
        self.consent()
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(lambda k:self.resume(k)[0],["intent-a","intent-b"]))
        self.assertEqual(sorted(codes),[200,409])
        self.assertEqual(self.facts(),("CREATED",2,None,1,1))

    def test_stale_retry_after_new_checkpoint_cannot_restore_old_state(self):
        self.consent()
        self.assertEqual(self.resume()[0],200)
        self.assertEqual(self.call(self.mock,self.path+"/pause",self.u,
            body={},intent="fixture-new-pause",version=2)[0],200)
        self.assertEqual(self.resume()[0],409)
        self.assertEqual(self.facts(),("PAUSED",3,"CREATED",1,1))
        self.assertEqual(self.resume("fixture-new-resume",3)[0],200)
        self.assertEqual(self.facts(),("CREATED",4,None,2,1))

    def test_unqualified_specialist_cannot_resume(self):
        self.consent()
        with psycopg.connect(self.admin,connect_timeout=4) as con:
            con.execute("UPDATE abc.memberships SET verified_qualification=false WHERE subject=%s",
                        (self.u,))
        self.assertEqual(self.resume()[0],403)
        self.assertEqual(self.facts(),("PAUSED",1,"CREATED",0,1))

    def test_expired_lifecycle_evidence_does_not_authorize_resume(self):
        self.consent()
        with psycopg.connect(self.admin,connect_timeout=4) as con:
            con.execute("UPDATE abc.consent_evidence SET status='EXPIRED' WHERE consent_id=%s",
                        (self.cid,))
        self.assertEqual(self.resume()[0],403)
        self.assertEqual(self.facts(),("PAUSED",1,"CREATED",0,1))

    def test_baseline_adapter_keeps_resume_closed_even_on_experiment_database(self):
        self.consent()
        with self.serve(PostgresStore(self.app)) as baseline:
            code,payload = self.resume(base=baseline)
        self.assertEqual((code,payload["error"]),(501,"resume_requires_eng14_and_verified_consent"))
        self.assertEqual(self.facts(),("PAUSED",1,"CREATED",0,1))


def answer_worker():
    writer = PGENG02CommandWriter(fixture_dsn("ABC_TEST_PG_ORCHESTRATOR_DSN"))
    payload = json.load(sys.stdin)
    subject = payload["subject"]
    if not subject.startswith("resume-specialist-") or not all(
        cmd["tenant_id"].startswith("resume-fixture-") and
        cmd["branch_id"].startswith("resume-branch-") for cmd in payload["commands"]
    ):
        raise RuntimeError("only locally generated resume fixtures are permitted")
    human = Principal(subject, ISSUER)
    service = WorkloadPrincipal(WORKLOAD_ISSUER,"svc:abc-eng02","ENG-02",payload["token_id"])
    results = []
    for command in payload["commands"]:
        try:
            results.append(writer.record_synthetic_answer(human, service, command))
        except DomainError as e:
            results.append({"status":e.status,"error":e.code})
    print(json.dumps({"pid":os.getpid(),"results":results}))


if __name__ == "__main__":
    if sys.argv[1:] == ["--answer-worker"]:
        answer_worker()
    else:
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(ConsentResumeAcceptance)
        if loader.errors or suite.countTestCases() != 13:
            raise SystemExit("exact thirteen fixture cases required")
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        raise SystemExit(0 if result.testsRun == 13 and not result.skipped and result.wasSuccessful() else 1)
