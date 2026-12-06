"""Contract and concurrency tests using a disposable PostgreSQL only."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import http.client
import json
import os
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
import time
import secrets
import unittest
from uuid import uuid4

import jwt
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo, conninfo_to_dict
from cryptography.hazmat.primitives.asymmetric import rsa
from jsonschema import Draft202012Validator, FormatChecker

from abc_foundation.appointments_pg import PostgresAppointments
from abc_foundation.http_api import create_oidc_pg_http_server
from abc_foundation.oidc import OIDCVerifier, Principal
from abc_foundation.pg_store import PostgresStore
from abc_foundation.store import DomainError

ISS = "https://calendar.example.test/realm"
ADDR = "/v1/appointments"
CONTRACT = Path(__file__).resolve().parents[3] / "contracts/v1"
START, END = "2031-03-20T10:00:00+03:30", "2031-03-20T10:30:00+03:30"
LATER = {"start_at":"2031-03-20T12:00:00+03:30","end_at":"2031-03-20T12:30:00+03:30"}
VALIDATOR = Draft202012Validator(json.loads((CONTRACT/"schemas/appointment.schema.json").read_text()),
                                 format_checker=FormatChecker())


class KeyStore:
    def __init__(self, key):
        self.public = key
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=self.public)


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),
                     "requires disposable calendar-enabled PostgreSQL")
class SalonAppointments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv("ABC_ENV")!="LOCAL_INTEGRATION_ONLY":
            raise RuntimeError("Local integration only")
        cls.admin=os.environ["ABC_TEST_PG_ADMIN_DSN"]
        login="calendar_ci_"+uuid4().hex[:16]
        password=secrets.token_urlsafe(24)
        ident=sql.Identifier(login)
        with psycopg.connect(cls.admin) as con:
            con.execute(sql.SQL("CREATE ROLE {} LOGIN INHERIT NOSUPERUSER NOBYPASSRLS PASSWORD {}").format(
                ident,sql.Literal(password)))
            con.execute(sql.SQL("GRANT abc_calendar_runtime TO {}").format(ident))
        def remove_login():
            with psycopg.connect(cls.admin) as con:
                con.execute(sql.SQL("DROP ROLE {}").format(ident))
        cls.addClassCleanup(remove_login)
        params=conninfo_to_dict(cls.admin)
        params.update(user=login,password=password)
        cls.calendar_dsn=make_conninfo(**params)
        cls.secrets=rsa.generate_private_key(public_exponent=65537,key_size=2048)

    def setUp(self):
        nonce=uuid4().hex
        self.tenant,self.branch,self.other_branch,self.other_tenant=(
            "tenant-"+nonce,"branch-"+nonce,"sister-"+nonce,"unrelated-"+nonce)
        self.staff,self.extra_staff,self.manager,self.reception=("staff-"+nonce,"extra-"+nonce,"manager-"+nonce,"desk-"+nonce)
        self.customer,self.extra_customer,self.three=("client-"+nonce,"second-"+nonce,"third-"+nonce)
        self.data={"branch_id":self.branch,"client_id":self.customer,"specialist_id":self.staff,
                   "service_id":"haircut","start_at":START,"end_at":END}
        self.app=PostgresAppointments(self.calendar_dsn)
        with psycopg.connect(self.admin) as con:
            con.execute("INSERT INTO abc.tenants VALUES(%s),(%s)",(self.tenant,self.other_tenant))
            for t,b in ((self.tenant,self.branch),(self.tenant,self.other_branch),(self.other_tenant,self.branch)):
                con.execute("INSERT INTO abc.branches VALUES(%s,%s)",(t,b))
                con.execute("INSERT INTO abc_calendar.branch_config VALUES(%s,%s,'Asia/Tehran',2)",(t,b))
                con.execute("INSERT INTO abc_calendar.services VALUES(%s,%s,'haircut',30,true)",(t,b))
                for client in (self.customer,self.extra_customer,self.three):
                    con.execute("INSERT INTO abc_calendar.admitted_clients VALUES(%s,%s,%s,true)",(t,b,client))
                for staff in (self.staff,self.extra_staff):
                    con.execute("""INSERT INTO abc_calendar.staff_windows VALUES
                        (%s,%s,'haircut',%s,%s,'2031-03-20T05:45Z','2031-03-20T15:45Z',true)""",(t,b,staff,ISS))
            for who,role in ((self.staff,"SPECIALIST"),(self.extra_staff,"SPECIALIST"),
                             (self.manager,"SALON_MANAGER"),(self.reception,"RECEPTION")):
                for b in (self.branch,self.other_branch):
                    con.execute("""INSERT INTO abc.memberships
                        (issuer,subject,tenant_id,branch_id,role,active)
                        VALUES(%s,%s,%s,%s,%s,true)""",(ISS,who,self.tenant,b,role))

    def actor(self, who=None):
        return Principal(subject=who or self.manager,issuer=ISS)

    def make(self, data=None, key="create-1", user=None):
        return self.app.create(self.actor(user), data or self.data, key)

    def modify(self, sql, args=()):
        with psycopg.connect(self.admin) as con:
            con.execute(sql,args)

    def failed(self, code, fn):
        with self.assertRaisesRegex(DomainError, "^"+code+"$"):
            fn()

    def counts(self):
        with psycopg.connect(self.admin) as con:
            return tuple(con.execute("SELECT count(*) FROM abc_calendar."+t+" WHERE tenant_id=%s",
                                     (self.tenant,)).fetchone()[0] for t in ("appointments","receipts"))

    def test_exact_contract_persists_after_adapter_restart_and_moves_same_record(self):
        old=self.make()
        self.assertEqual(old["start_at"],"2031-03-20T06:30:00.000000Z")
        self.assertEqual(old["timezone"],"Asia/Tehran")
        VALIDATOR.validate(old)
        fresh_app=PostgresAppointments(self.calendar_dsn)
        new=fresh_app.reschedule(self.actor(),old["appointment_id"],LATER,"move-1",0)
        VALIDATOR.validate(new)
        self.assertEqual(new["record_version"],1)
        self.assertEqual(old["appointment_id"],new["appointment_id"])
        self.assertEqual(fresh_app.get(self.actor(),old["appointment_id"]),new)
        self.assertEqual(self.counts(),(1,2))

    def test_replay_uses_same_response_and_changed_payload_conflicts(self):
        old=self.make()
        self.assertEqual(self.make(),old)
        self.failed("appointment_idempotency_conflict",lambda: self.make(self.data|{"client_id":self.extra_customer}))
        target=old["appointment_id"]
        reply=self.app.reschedule(self.actor(),target,LATER|{"reason":"synthetic move"},"move-1",0)
        self.assertEqual(self.app.reschedule(self.actor(),target,LATER|{"reason":"synthetic move"},"move-1",0),reply)
        self.failed("appointment_idempotency_conflict",lambda:self.app.reschedule(
            self.actor(),target,LATER|{"reason":"second synthetic move"},"move-1",0))
        self.assertEqual(self.counts(),(1,2))
        with psycopg.connect(self.admin) as con:
            row=con.execute("SELECT command FROM abc_calendar.receipts WHERE appointment_id=%s AND operation='RESCHEDULE'",
                            (target,)).fetchone()[0]
        self.assertIn("reason_sha256",row)
        self.assertNotIn("synthetic move",repr(row))

    def test_stale_expected_version_and_old_receipt_do_not_change_current_state(self):
        old=self.make()
        moved=self.app.reschedule(self.actor(),old["appointment_id"],LATER,"move-1",0)
        self.failed("appointment_version_conflict",lambda:self.app.reschedule(
            self.actor(),old["appointment_id"],LATER,"move-2",0))
        self.assertEqual(self.make(),old)
        self.assertEqual(self.app.get(self.actor(),old["appointment_id"]),moved)

    def test_same_staff_or_client_cannot_double_book_across_two_branches(self):
        self.make()
        b=self.data|{"branch_id":self.other_branch}
        self.failed("appointment_slot_conflict",lambda:self.make(b|{"client_id":self.extra_customer},"staff-conflict"))
        self.failed("appointment_slot_conflict",lambda:self.make(b|{"specialist_id":self.extra_staff},"client-conflict"))
        adjacent=b|{"start_at":END,"end_at":"2031-03-20T11:00:00+03:30"}
        self.assertEqual(self.make(adjacent,"adjacent")["state"],"CONFIRMED")
        self.assertEqual(self.counts(),(2,2))

    def test_tenant_boundary_keeps_same_branch_and_staff_independent(self):
        original=self.make()
        foreign="foreign-"+uuid4().hex
        self.modify("""INSERT INTO abc.memberships
          (issuer,subject,tenant_id,branch_id,role,active) VALUES(%s,%s,%s,%s,'RECEPTION',true)""",
          (ISS,foreign,self.other_tenant,self.branch))
        self.failed("appointment_not_found",lambda:self.app.get(self.actor(foreign),original["appointment_id"]))
        self.assertEqual(self.make(key="foreign",user=foreign)["tenant_id"],self.other_tenant)

    def test_branch_capacity_counts_other_specialists_under_a_specialist_caller(self):
        self.modify("UPDATE abc_calendar.branch_config SET capacity=1 WHERE tenant_id=%s AND branch_id=%s",
                    (self.tenant,self.branch))
        self.make()
        other=self.data|{"client_id":self.extra_customer,"specialist_id":self.extra_staff}
        self.failed("appointment_capacity_conflict",lambda:self.make(other,"capacity",self.extra_staff))

    def test_capacity_counts_simultaneous_intervals_not_intersecting_rows(self):
        self.make()
        self.make(self.data|{"client_id":self.extra_customer,"start_at":END,
                            "end_at":"2031-03-20T11:00:00+03:30"},"second")
        candidate=self.data|{"client_id":self.three,"specialist_id":self.extra_staff,
            "start_at":"2031-03-20T10:15:00+03:30","end_at":"2031-03-20T10:45:00+03:30"}
        self.assertEqual(self.make(candidate,"crosses-both")["state"],"CONFIRMED")
        self.assertEqual(self.counts(),(3,3))

    def test_service_release_staff_shift_and_client_admission_fail_closed(self):
        self.modify("UPDATE abc_calendar.services SET released=false WHERE tenant_id=%s",(self.tenant,))
        self.failed("appointment_service_unreleased",self.make)
        self.modify("UPDATE abc_calendar.services SET released=true WHERE tenant_id=%s",(self.tenant,))
        self.failed("appointment_duration_invalid",lambda:self.make(self.data|{"end_at":"2031-03-20T10:31:00+03:30"}))
        self.failed("appointment_staff_unavailable",lambda:self.make(self.data|
            {"start_at":"2031-03-20T23:00:00+03:30","end_at":"2031-03-20T23:30:00+03:30"}))
        self.modify("UPDATE abc_calendar.admitted_clients SET active=false WHERE tenant_id=%s AND client_id=%s",
                    (self.tenant,self.customer))
        self.failed("appointment_client_unavailable",self.make)
        self.assertEqual(self.counts(),(0,0))

    def test_specialist_only_reads_own_and_cannot_move_or_impersonate(self):
        booking=self.make(user=self.staff)
        self.assertEqual(self.app.get(self.actor(self.staff),booking["appointment_id"]),booking)
        self.failed("appointment_not_found",lambda:self.app.get(self.actor(self.extra_staff),booking["appointment_id"]))
        self.failed("appointment_role_denied",lambda:self.make(
            self.data|{"specialist_id":self.extra_staff},"other-staff",self.staff))
        self.failed("appointment_role_denied",lambda:self.app.reschedule(
            self.actor(self.staff),booking["appointment_id"],LATER,"forbidden",0))

    def test_membership_revoked_and_ambiguous_branch_denied(self):
        own=self.make(user=self.reception)
        self.modify("UPDATE abc.memberships SET active=false WHERE subject=%s",(self.reception,))
        self.failed("appointment_not_found",lambda:self.app.get(self.actor(self.reception),own["appointment_id"]))
        self.failed("appointment_branch_denied",lambda:self.make(user=self.reception))
        self.modify("""INSERT INTO abc.memberships
          (issuer,subject,tenant_id,branch_id,role,active) VALUES(%s,%s,%s,%s,'RECEPTION',true)""",
          (ISS,self.manager,self.other_tenant,self.branch))
        self.failed("appointment_branch_denied",self.make)

    def test_duplicated_concurrent_command_creates_one_appointment_and_receipt(self):
        with ThreadPoolExecutor(4) as pool:
            attempts=list(pool.map(lambda _:self.make(),range(8)))
        self.assertTrue(all(x==attempts[0] for x in attempts))
        self.assertEqual(self.counts(),(1,1))

    def test_concurrent_different_intents_cannot_take_same_specialist_slot(self):
        def attempt(i):
            try:
                self.make(key=f"request-{i}")
                return "OK"
            except DomainError as exc:
                return exc.code
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(attempt,range(2)),["OK","appointment_slot_conflict"])
        self.assertEqual(self.counts(),(1,1))

    def test_concurrent_moves_compare_one_version_and_write_one_receipt(self):
        booking=self.make()
        def attempt(i):
            try:
                self.app.reschedule(self.actor(),booking["appointment_id"],LATER,f"move-{i}",0)
                return "OK"
            except DomainError as exc:
                return exc.code
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(attempt,range(2)),["OK","appointment_version_conflict"])
        self.assertEqual(self.counts(),(1,2))

    def test_receipt_failure_rolls_back_the_booking(self):
        marker = self.tenant # only this fixture is affected, including other suites in the same DB
        ddl = sql.SQL("""CREATE FUNCTION abc_calendar.reject_test_receipt() RETURNS trigger
            LANGUAGE plpgsql AS $body$ BEGIN IF NEW.tenant_id={} THEN
              RAISE EXCEPTION 'injected_receipt_failure';
            END IF; RETURN NEW; END $body$""").format(sql.Literal(marker))
        with psycopg.connect(self.admin) as con:
            con.execute(ddl)
            con.execute("""CREATE TRIGGER reject_test_receipt BEFORE INSERT ON abc_calendar.receipts
                        FOR EACH ROW EXECUTE FUNCTION abc_calendar.reject_test_receipt()""")
        try:
            with self.assertRaisesRegex(psycopg.errors.RaiseException,"injected_receipt_failure"):
                self.make()
            self.assertEqual(self.counts(),(0,0))
        finally:
            self.modify("DROP TRIGGER reject_test_receipt ON abc_calendar.receipts")
            self.modify("DROP FUNCTION abc_calendar.reject_test_receipt()")
        self.make()
        self.assertEqual(self.counts(),(1,1))

    def test_database_runtime_cannot_write_directly_or_read_another_scope(self):
        self.make()
        with psycopg.connect(self.calendar_dsn) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM abc_calendar.appointments").fetchone()[0],0)
            with self.assertRaises(psycopg.errors.InsufficientPrivilege), con.transaction():
                con.execute("UPDATE abc_calendar.appointments SET record_version=77")
            with self.assertRaises(psycopg.errors.InsufficientPrivilege), con.transaction():
                con.execute("DELETE FROM abc_calendar.receipts")
        self.failed("invalid_calendar_database_role",lambda:PostgresAppointments(self.admin).get(
            self.actor(),"00000000-0000-0000-0000-000000000000"))

    def test_existing_oidc_transport_supports_routes_only_with_explicit_calendar_adapter(self):
        verifier=OIDCVerifier(issuer=ISS,audience="abc-api",jwks_uri=ISS+"/keys",
                              jwks_client=KeyStore(self.secrets.public_key()))
        now=int(time.time())
        bearer=jwt.encode({"iss":ISS,"aud":"abc-api","sub":self.reception,"exp":now+60,"iat":now-1,
                           "nbf":now-1,"tenant_id":"irrelevant","roles":["ORG_OWNER"]},
                          self.secrets,algorithm="RS256",headers={"kid":"local-test-key"})
        for enabled in (False,True):
            with create_oidc_pg_http_server(PostgresStore(os.environ["ABC_TEST_PG_DSN"]),
                                           verifier,appointments=self.app if enabled else None) as server:
                thread=Thread(target=server.serve_forever,daemon=True)
                thread.start()
                def request(method,path,body=None,headers=None):
                    con=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                    try:
                        con.request(method,path,json.dumps(body) if body is not None else None,
                                    headers={"Authorization":"Bearer "+bearer,"Content-Type":"application/json",**(headers or {})})
                        r=con.getresponse()
                        return r.status,json.loads(r.read())
                    finally:
                        con.close()
                try:
                    status,body=request("POST",ADDR,self.data,{"Idempotency-Key":"http-create"})
                    self.assertEqual(status,200 if enabled else 501)
                    if not enabled:
                        continue
                    VALIDATOR.validate(body)
                    addr=ADDR+"/"+body["appointment_id"]
                    self.assertEqual(request("GET",addr),(200,body))
                    status,moved=request("POST",addr+"/reschedule",LATER,
                                         {"Idempotency-Key":"http-move","X-Expected-State-Version":"0"})
                    self.assertEqual((status,moved["record_version"]),(200,1))
                    self.assertEqual(request("GET",addr),(200,moved))
                finally:
                    server.shutdown()
                    thread.join(timeout=5)

    def test_contract_request_fields_and_offset_are_enforced(self):
        for change, expected in (({"tenant_id":"forged"},"invalid_appointment_body"),
                                 ({"start_at":"2031-03-20T10:00:00"},"invalid_appointment_timestamp"),
                                 ({"start_at":END},"invalid_appointment_window")):
            body=deepcopy(self.data)|change
            self.failed(expected,lambda:self.make(body))
        self.assertEqual(self.counts(),(0,0))
