"""Disposable end-to-end evidence for immutable, permission-bound originals."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import time
from threading import Event,Thread
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from jsonschema import Draft202012Validator, FormatChecker

from abc_foundation.http_api import create_oidc_pg_http_server
from abc_foundation.oidc import OIDCVerifier
from abc_foundation.store import DomainError
from abc_foundation.synthetic_original_custody import OriginalCustody
import test_canonical_consent_preview as canonical
import test_salon_appointments_pg as fixtures

PATH="/_calendar/v1/synthetic-original/"
SCHEMA=Path(__file__).resolve().parents[3]/"contracts/review/abc_synthetic_original_receipt.v1.schema.json"
VERIFY=Draft202012Validator(json.loads(SCHEMA.read_text()),format_checker=FormatChecker())


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class SyntheticOriginalCustody(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        canonical.CanonicalConsentPreview.setUpClass.__func__(cls)
        login="original_ci_"+uuid4().hex[:12]
        password=secrets.token_urlsafe(24)
        role=sql.Identifier(login)
        with psycopg.connect(cls.admin) as con:
            con.execute(sql.SQL("CREATE ROLE {} LOGIN INHERIT NOSUPERUSER NOBYPASSRLS PASSWORD {}").format(
                role,sql.Literal(password)))
            con.execute(sql.SQL("GRANT abc_fixture_original_runtime TO {}").format(role))
        def cleanup():
            with psycopg.connect(cls.admin) as con:
                con.execute(sql.SQL("DROP ROLE {}").format(role))
        cls.addClassCleanup(cleanup)
        args=conninfo_to_dict(cls.admin)
        args.update(user=login,password=password)
        cls.original_dsn=make_conninfo(**args)

    actor=canonical.CanonicalConsentPreview.actor
    make=canonical.CanonicalConsentPreview.make
    modify=canonical.CanonicalConsentPreview.modify
    bearer=canonical.CanonicalConsentPreview.bearer
    consult=canonical.CanonicalConsentPreview.consult
    booked=canonical.CanonicalConsentPreview.booked
    cmd=canonical.CanonicalConsentPreview.cmd
    store=staticmethod(canonical.CanonicalConsentPreview.store)
    http=canonical.CanonicalConsentPreview.http

    def setUp(self):
        canonical.CanonicalConsentPreview.setUp(self)
        self.custody=OriginalCustody(self.original_dsn)

    def grant_purpose(self,purpose):
        proof=str(uuid4())
        self.cmd("ack",self.client,purpose=purpose,ref=proof)
        self.cmd("approve",self.reviewer,purpose=purpose,ref=proof)
        return proof

    def grant_both(self):
        return [self.grant_purpose(p) for p in ("CAPTURE","AI_PROCESSING")]

    def call(self,action,**fields):
        body={"session_id":self.sid}|fields
        receipt=self.custody.handle(self.store(),self.actor(self.staff),action,body)
        VERIFY.validate(receipt)
        return receipt

    def register(self,fixture="REFERENCE",key=None):
        return self.call("register",fixture=fixture,request_id=key or str(uuid4()))

    def raw_rows(self):
        # Inspect immutable bytes only through operator-owned disposable SQL.
        with psycopg.connect(self.admin) as con:
            return con.execute("""SELECT asset_id,original_version,supersedes_asset_id,encode(pixel_digest,'hex'),pixels
                              FROM abc_fixture_originals.originals
                              WHERE session_id=%s ORDER BY original_version""",(self.sid,)).fetchall()

    @contextmanager
    def server(self,enabled=True):
        v=OIDCVerifier(issuer=fixtures.ISS,audience="abc-api",jwks_uri=fixtures.ISS+"/keys",
                       jwks_client=fixtures.KeyStore(self.secrets.public_key()))
        with create_oidc_pg_http_server(self.store(),v,appointments=self.app,calendar_workspace=True,
             consent_lab=self.lab,original_custody=self.custody if enabled else None) as server:
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try: yield server.server_port
            finally:
                server.shutdown()
                thread.join(timeout=5)

    def test_positive_registration_reload_replacement_and_idempotency(self):
        self.grant_both()
        key=str(uuid4())
        with ThreadPoolExecutor(6) as pool:
            results=list(pool.map(lambda _:self.register(key=key),range(8)))
        first=results[0]
        self.assertEqual(results,[first]*8)
        first_bytes=self.raw_rows()[0]
        self.assertEqual(first["original_version"],1)
        self.assertEqual(str(first_bytes[0]),first["asset_id"])
        self.assertEqual(len(first_bytes[4]),196608)
        self.assertEqual(first["pixel_digest"],first_bytes[3])
        self.custody=OriginalCustody(self.original_dsn)
        self.assertEqual(self.call("read"),first)
        with self.assertRaisesRegex(DomainError,"fixture_original_conflict"):
            self.register("REFERENCE_ALT",key)
        second=self.register("REFERENCE_ALT")
        self.assertEqual(second["original_version"],2)
        self.assertEqual(second["supersedes_asset_id"],first["asset_id"])
        self.assertNotEqual(first["pixel_digest"],second["pixel_digest"])
        self.assertEqual(self.raw_rows()[0],first_bytes)
        self.assertEqual(len(self.raw_rows()),2)
        self.assertFalse(self.call("read",asset_id=first["asset_id"])["is_current"])
        with self.assertRaisesRegex(DomainError,"fixture_original_denied"):
            self.call("check",asset_id=first["asset_id"])
        self.assertEqual(self.call("check",asset_id=second["asset_id"]),second)
        self.assertNotIn("pixels",second)
        self.assertNotIn("storage_key",second)
        canonical.CanonicalConsentPreview.no_media(self)

    def test_revoke_and_regrant_never_resurrects_old_proof(self):
        capture,_=self.grant_both()
        old=self.register()
        self.cmd("withdraw",self.client,ref=capture)
        for mode,extra in (("read",{}),("check",{"asset_id":old["asset_id"]}),
                           ("register",{"fixture":"REFERENCE","request_id":str(uuid4())})):
            with self.assertRaisesRegex(DomainError,"fixture_original_denied"):
                self.call(mode,**extra)
        self.grant_purpose("CAPTURE")
        with self.assertRaisesRegex(DomainError,"fixture_original_denied"):
            self.call("read")
        new=self.register("REFERENCE_ALT")
        self.assertEqual(new["original_version"],2)
        self.assertNotIn("supersedes_asset_id",new)  # predecessor from revoked consent is not public
        self.assertEqual(self.call("read"),new)
        with self.assertRaisesRegex(DomainError,"fixture_original_denied"):
            self.call("read",asset_id=old["asset_id"])

    def test_role_scope_and_low_quality(self):
        self.grant_purpose("CAPTURE")
        with self.assertRaisesRegex(DomainError,"fixture_original_denied"):
            self.register()
        self.grant_purpose("AI_PROCESSING")
        with self.assertRaisesRegex(DomainError,"fixture_original_quality_required"):
            self.register("SOFT_FOCUS")
        self.assertEqual(self.raw_rows(),[])
        good=self.register()
        with self.assertRaisesRegex(DomainError,"fixture_original_denied"):
            self.call("read",session_id=self.second)
        with self.server(False) as port:
            self.assertEqual(self.http(port,"/workspace/original-custody.js")[0],404)
            self.assertEqual(self.http(port,PATH+"read",{"session_id":self.sid},self.staff)[0],404)
        with self.server() as port:
            for actor in (self.client,self.reviewer,self.extra_staff,self.reception):
                self.assertEqual(self.http(port,PATH+"read",{"session_id":self.sid},actor)[0],403)
            code,receipt=self.http(port,PATH+"read",{"session_id":self.sid},self.staff)
            self.assertEqual(code,200)
            self.assertEqual(json.loads(receipt),good)
            self.assertEqual(self.http(port,PATH+"register",{"session_id":self.sid,"fixture":"REFERENCE",
                                  "request_id":str(uuid4()),"pixels":"not-allowed"},self.staff)[0],400)
            self.assertEqual(self.http(port,"/v1/consultations/"+self.sid+"/media",{},self.staff)[0],501)

    def test_inflight_read_cannot_outpace_committing_revocation(self):
        capture,_=self.grant_both()
        self.register()
        starting=Event()
        def verify():
            starting.set()
            return self.call("read")
        with psycopg.connect(self.admin) as writer, ThreadPoolExecutor(1) as pool:
            # Hold an actual UPDATE lock on the canonical record. A previous
            # snapshot must not make this original visible after commit.
            writer.execute("""UPDATE abc.consent_evidence
              SET status='WITHDRAWN',revoked_at=clock_timestamp() WHERE consent_id=%s""",(capture,))
            reading=pool.submit(verify)
            self.assertTrue(starting.wait(3))
            # Observe the lock wait rather than depending on a scheduler sleep.
            deadline=time.monotonic()+5
            login=conninfo_to_dict(self.original_dsn)["user"]
            with psycopg.connect(self.admin,autocommit=True) as monitor:
                while True:
                    blocked=monitor.execute("""SELECT EXISTS(SELECT 1 FROM pg_stat_activity
                      WHERE usename=%s AND wait_event_type='Lock' AND query LIKE '%%abc_fixture_originals.transact%%')""",
                      (login,)).fetchone()[0]
                    if blocked or time.monotonic()>=deadline:
                        break
                    time.sleep(0.03)
            writer.commit()
            self.assertTrue(blocked,"reader never reached the canonical row lock")
            with self.assertRaisesRegex(DomainError,"fixture_original_denied"):
                reading.result(timeout=8)

    def test_bytes_and_table_writes_cannot_bypass_broker(self):
        self.grant_both()
        with psycopg.connect(self.original_dsn) as con:
            for op in ("SELECT pixels FROM abc_fixture_originals.originals",
                       "UPDATE abc_fixture_originals.originals SET pixels=''","SET ROLE abc_fixture_original_broker"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege),con.transaction():
                    con.execute(op)
            # Even the dedicated harness cannot substitute arbitrary bytes under a built-in label.
            con.execute("SELECT set_config('abc.fixture_subject',%s,true),set_config('abc.fixture_issuer',%s,true)",
                        (self.staff,fixtures.ISS))
            with self.assertRaisesRegex(psycopg.errors.RaiseException,"fixture_original_invalid"),con.transaction():
                con.execute("SELECT abc_fixture_originals.transact('REGISTER',%s,0,%s,NULL,'REFERENCE',%s)",
                            (self.sid,uuid4(),bytes(196608)))
        self.assertEqual(self.raw_rows(),[])

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set Chromium")
    def test_browser_lost_reply_reload_replacement_and_revocation(self):
        from playwright.sync_api import expect,sync_playwright
        capture,_=self.grant_both()
        with self.server() as port,sync_playwright() as p:
            url=f"http://127.0.0.1:{port}"
            b=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],args=["--no-sandbox"])
            ctx=b.new_context(viewport={"width":390,"height":844},extra_http_headers={"Authorization":self.bearer(self.staff)})
            page=ctx.new_page(); unsolicited=[]; errors=[]
            page.on("request",lambda r:unsolicited.append(r.url) if not r.url.startswith(url+"/") else None)
            page.on("pageerror",lambda e:errors.append(str(e)))
            attempts=[]
            def lose_first_reply(route):
                attempts.append(route.request.post_data_json)
                if len(attempts)==1:
                    self.assertEqual(route.fetch().status,200)
                    route.abort()
                else:
                    route.continue_()
            page.route("**/synthetic-original/register",lose_first_reply)
            def open_consultation():
                page.goto(url+"/workspace/consent-lab.html")
                page.locator("#session").fill(self.sid)
                page.locator("#open button").click()
                expect(page.locator("#original-custody")).to_be_visible()
            original=page.locator("#original-custody")
            quality=page.locator("#capture-quality")
            def select(code):
                quality.locator("select").select_option(code)
                quality.locator("button").click()
                expect(quality.get_by_role("status")).to_contain_text("قابل بررسی است")
            def action(key):
                original.locator(f'button[data-action="{key}"]').click()
            open_consultation();select("REFERENCE");action("register")
            expect(original.get_by_role("status")).to_contain_text("پاسخ قطعی نرسید")
            action("register")
            expect(original.get_by_role("status")).to_contain_text("اصل نمونه ثبت شد")
            self.assertEqual(attempts[0],attempts[1])
            self.assertEqual(len(self.raw_rows()),1)
            first_hash=original.locator("details bdi").text_content()
            open_consultation();action("read")
            expect(original.get_by_role("status")).to_contain_text("اصل فعلی خوانده شد")
            self.assertEqual(original.locator("details bdi").text_content(),first_hash)
            select("REFERENCE_ALT");action("register")
            expect(original.get_by_role("status")).to_contain_text("اصل نمونه ثبت شد")
            self.assertEqual(len(self.raw_rows()),2)
            self.assertNotEqual(original.locator("details bdi").text_content(),first_hash)
            action("check")
            expect(original.get_by_role("status")).to_contain_text("تحویل واقعی مجاز نیست")
            self.cmd("withdraw",self.client,ref=capture)
            action("check")
            expect(original.get_by_role("status")).to_contain_text("مجاز نیست")
            expect(original.locator("details")).to_be_hidden()
            self.assertEqual(unsolicited,[])
            self.assertEqual(errors,[])
            ctx.close()
            b.close()
