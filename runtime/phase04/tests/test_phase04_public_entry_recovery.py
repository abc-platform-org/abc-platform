"""One correlated local foundation run: signed HTTP → PG → process crash → replay.

Fixtures only. This deliberately does not enable the still-unapproved workflow
resume command, the v3 engine graph, media capture, or managed deployment.
"""
from contextlib import contextmanager
import json
import multiprocessing
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from types import SimpleNamespace

import jwt
import psycopg
from cryptography.hazmat.primitives.asymmetric import rsa

from abc_foundation.http_api import create_oidc_pg_http_server
from abc_foundation.oidc import OIDCVerifier
from abc_foundation.pg_outbox import OutboxDispatcher
from abc_foundation.pg_store import PostgresStore
from abc_foundation.session_index_consumer import SessionIndexConsumer
from abc_foundation.store import DomainError


ISSUER = "https://phase04-recovery.example.test"
ENDPOINT = "/v1/consultations"
KEYS = ("ABC_TEST_PG_ADMIN_DSN", "ABC_TEST_PG_DSN", "ABC_TEST_PG_WORKER_DSN")
CRASH_AFTER_COMMIT = 27


def project_then_crash(worker, consumer_id, session_id):
    consumer = SessionIndexConsumer(worker, consumer_id)
    consumer.dispatcher.register(consumer_id)
    item = consumer.dispatcher.lease(consumer_id)
    if item is None or consumer.project(item) != session_id:
        raise RuntimeError("expected the correlated session projection")
    # Intentionally exit without cleanup or ACK, after the effect committed.
    os._exit(CRASH_AFTER_COMMIT)


def recover_worker(worker, consumer_id):
    consumer = SessionIndexConsumer(worker, consumer_id)
    if consumer.run_once() != "PROJECTED" or consumer.run_once() is not None:
        raise RuntimeError("expected one recovered delivery, then an empty queue")


@unittest.skipUnless(all(os.getenv(k) for k in KEYS), "requires disposable PostgreSQL")
class PublicEntryRecovery(unittest.TestCase):
    issuer = ISSUER

    def setUp(self):
        self.assertEqual(os.getenv("ABC_ENV"), "LOCAL_INTEGRATION_ONLY")
        self.admin, self.app, self.worker = (os.environ[k] for k in KEYS)
        self.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        suffix = uuid.uuid4().hex
        self.tenant, self.branch = "p04-t-"+suffix, "p04-b-"+suffix
        self.subject, self.other = "p04-s-"+suffix, "p04-other-"+suffix
        self.consumer = "p04-recover-"+suffix
        with psycopg.connect(self.admin, connect_timeout=4) as con:
            for tenant, branch, subject in (
                (self.tenant, self.branch, self.subject),
                ("other-"+self.tenant, "other-"+self.branch, self.other),
            ):
                con.execute("INSERT INTO abc.tenants VALUES (%s)", (tenant,))
                con.execute("INSERT INTO abc.branches VALUES (%s,%s)", (tenant, branch))
                con.execute("""INSERT INTO abc.memberships
                    (issuer,subject,tenant_id,branch_id,role,active)
                    VALUES (%s,%s,%s,%s,'SPECIALIST',true)""",
                    (self.issuer, subject, tenant, branch))
            con.execute("""INSERT INTO abc.worker_subscriptions
                (consumer_id,tenant_id,event_type,active)
                VALUES (%s,%s,'SESSION_CREATED',true)""", (self.consumer, self.tenant))

    def get_signing_key_from_jwt(self, token):
        if jwt.get_unverified_header(token).get("kid") != "recovery-fixture":
            raise jwt.PyJWKClientError("unexpected fixture key")
        return SimpleNamespace(key=self.signer.public_key())

    def bearer(self, subject):
        now = int(time.time())
        return jwt.encode({"iss": self.issuer, "aud": "abc-api", "sub": subject,
                           "iat": now, "nbf": now, "exp": now+90},
                          self.signer, algorithm="RS256", headers={"kid":"recovery-fixture"})

    @contextmanager
    def serve(self):
        verifier = OIDCVerifier(issuer=self.issuer, audience="abc-api",
                                jwks_uri=self.issuer+"/keys", jwks_client=self)
        with create_oidc_pg_http_server(PostgresStore(self.app), verifier) as api:
            thread = threading.Thread(target=api.serve_forever,
                                      kwargs={"poll_interval":0.05}, daemon=True)
            thread.start()
            try:
                yield "http://127.0.0.1:"+str(api.server_port)
            finally:
                api.shutdown()
                thread.join(timeout=5)
                self.assertFalse(thread.is_alive())

    def call(self, base, path, subject, *, body=None, intent=None, version=None):
        headers = {}
        if subject is not None:
            headers["Authorization"] = "Bearer "+self.bearer(subject)
        if intent is not None:
            headers["Idempotency-Key"] = intent
        if version is not None:
            headers["X-Expected-State-Version"] = str(version)
        if body is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(base+path,
            data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as response:
            with response:
                return response.code, json.load(response)

    def spawn(self, target, args, expected):
        proc = multiprocessing.get_context("spawn").Process(target=target, args=args)
        proc.start()
        try:
            proc.join(timeout=20)
            self.assertFalse(proc.is_alive(), "fixture worker did not exit")
            self.assertEqual(proc.exitcode, expected)
        finally:
            if proc.is_alive():
                proc.kill()
                proc.join(timeout=5)
            proc.close()

    def test_signed_create_checkpoint_reconnect_and_single_effect_after_crash(self):
        body = {"scope":"IN_SALON_SHARED_SCREEN", "branch_id":self.branch}
        intent = "phase04-recovery-"+uuid.uuid4().hex
        with self.serve() as api:
            status, created = self.call(api, ENDPOINT, self.subject, body=body, intent=intent)
            self.assertEqual(status, 200)
            self.assertEqual(created["tenant_id"], self.tenant)
            sid = created["session_id"]
            checkpoint = "/_foundation/v0/consultations/"+sid
            status, paused = self.call(api, checkpoint+"/pause", self.subject,
                body={}, intent=intent+"-pause", version=0)
            self.assertEqual((status, paused["state"], paused["state_version"]), (200,"PAUSED",1))

        self.spawn(project_then_crash, (self.worker,self.consumer,sid), CRASH_AFTER_COMMIT)
        with psycopg.connect(self.admin, connect_timeout=4) as con:
            rows = con.execute("""SELECT d.event_id,d.lease_token,d.state,d.attempts
                FROM abc.event_delivery d JOIN abc.session_index_projection p
                ON d.consumer_id=p.consumer_id AND d.event_id=p.event_id
                WHERE d.consumer_id=%s AND p.session_id=%s""", (self.consumer,sid)).fetchall()
            self.assertEqual(len(rows), 1)
            eid, stale, state, attempts = rows[0]
            self.assertEqual((state,attempts), ("LEASED",1))
            # Advance only this fixture clock deadline, not the runtime code.
            con.execute("""UPDATE abc.event_delivery SET lease_until=clock_timestamp()-interval '1 second'
                WHERE consumer_id=%s AND event_id=%s""", (self.consumer,eid))
        self.spawn(recover_worker, (self.worker,self.consumer), 0)
        with self.assertRaises(DomainError) as stale_receipt:
            OutboxDispatcher(self.worker).complete(self.consumer,str(eid),str(stale),succeeded=True)
        self.assertEqual(stale_receipt.exception.status, 409)

        with self.serve() as api:
            path = ENDPOINT+"/"+sid
            self.assertEqual(self.call(api,path,None)[0],401)
            self.assertEqual(self.call(api,path,self.other)[0],404)
            status, read = self.call(api,path,self.subject)
            self.assertEqual((status,read["session_id"],read["state"],read["state_version"]),
                             (200,sid,"PAUSED",1))
            self.assertEqual(self.call(api,ENDPOINT,self.subject,body=body,intent=intent),(200,created))
            self.assertEqual(self.call(api,checkpoint+"/pause",self.subject,body={},
                                       intent=intent+"-pause",version=0),(200,paused))
            status, denied = self.call(api,checkpoint+"/resume",self.subject,body={},
                                       intent=intent+"-resume",version=1)
            self.assertEqual((status,denied["error"]),
                             (501,"resume_requires_eng14_and_verified_consent"))
            self.assertEqual(self.call(api,path,self.subject),(200,read))
            capture_status, capture = self.call(api,path+"/media",self.subject,
                                               body={},version=1)
            self.assertEqual((capture_status,capture["error"]),
                             (403,"pre_capture_consent_or_session_denied"))
            with psycopg.connect(self.admin, connect_timeout=4) as con:
                con.execute("UPDATE abc.memberships SET active=false WHERE issuer=%s AND subject=%s",
                            (self.issuer,self.subject))
            self.assertEqual(self.call(api,path,self.subject)[0],404)
            self.assertEqual(self.call(api,ENDPOINT,self.subject,body=body,intent=intent)[0],403)
            self.assertEqual(self.call(api,checkpoint+"/pause",self.subject,body={},
                                       intent=intent+"-pause",version=0)[0],404)

        with psycopg.connect(self.admin, connect_timeout=4) as con:
            delivery = con.execute("""SELECT state,attempts FROM abc.event_delivery
                WHERE consumer_id=%s AND event_id=%s""", (self.consumer,eid)).fetchone()
            projections = con.execute("""SELECT event_id,tenant_id,branch_id,session_id::text
                FROM abc.session_index_projection WHERE consumer_id=%s""", (self.consumer,)).fetchall()
            event_count = con.execute("""SELECT count(*) FROM abc.outbox WHERE tenant_id=%s
                AND event_json->>'event_type'='SESSION_CREATED'""", (self.tenant,)).fetchone()[0]
        self.assertEqual(delivery, ("ACKED",2))
        self.assertEqual(projections, [(eid,self.tenant,self.branch,sid)])
        self.assertEqual(event_count,1)
