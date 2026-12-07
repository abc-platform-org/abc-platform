"""Prove isolated preview custody, explicit consent, and rejection of late output."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
from threading import Thread
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict,make_conninfo
from jsonschema import Draft202012Validator,FormatChecker
from PIL import Image

from abc_foundation.http_api import create_oidc_pg_http_server
from abc_foundation.oidc import OIDCVerifier
from abc_foundation.store import DomainError
from abc_foundation.synthetic_private_preview import PrivatePreview
from abc_foundation.synthetic_preview_visual import compose_verified_preview
import test_salon_appointments_pg as appointment
import test_synthetic_original_custody as original

URL="/_calendar/v1/synthetic-private-preview/"
SCHEMA=Path(__file__).resolve().parents[3]/"contracts/review/abc_synthetic_private_preview.v1.schema.json"
RESULT=Draft202012Validator(json.loads(SCHEMA.read_text()),format_checker=FormatChecker())


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class SyntheticPrivatePreview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        original.SyntheticOriginalCustody.setUpClass.__func__(cls)
        login="preview_ci_"+uuid4().hex[:12]
        password=secrets.token_urlsafe(24)
        name=sql.Identifier(login)
        with psycopg.connect(cls.admin) as con:
            con.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS INHERIT PASSWORD {}").format(
                name,sql.Literal(password)))
            con.execute(sql.SQL("GRANT abc_fixture_preview_runtime TO {}").format(name))
        def cleanup():
            with psycopg.connect(cls.admin) as con:
                con.execute(sql.SQL("DROP ROLE {}").format(name))
        cls.addClassCleanup(cleanup)
        args=conninfo_to_dict(cls.admin)
        args.update(user=login,password=password)
        cls.preview_dsn=make_conninfo(**args)

    actor=original.SyntheticOriginalCustody.actor
    make=original.SyntheticOriginalCustody.make
    modify=original.SyntheticOriginalCustody.modify
    bearer=original.SyntheticOriginalCustody.bearer
    consult=original.SyntheticOriginalCustody.consult
    booked=original.SyntheticOriginalCustody.booked
    cmd=original.SyntheticOriginalCustody.cmd
    store=staticmethod(original.SyntheticOriginalCustody.store)
    http=original.SyntheticOriginalCustody.http
    call=original.SyntheticOriginalCustody.call
    register=original.SyntheticOriginalCustody.register
    grant_purpose=original.SyntheticOriginalCustody.grant_purpose
    grant_both=original.SyntheticOriginalCustody.grant_both
    raw_rows=original.SyntheticOriginalCustody.raw_rows

    def setUp(self):
        original.SyntheticOriginalCustody.setUp(self)
        self.preview=PrivatePreview(self.preview_dsn)

    def storage(self):
        ref=str(uuid4())
        base={"session_id":self.sid,"purpose":"PREVIEW_STORAGE","evidence_id":ref}
        self.lab.transition(self.actor(self.client),"ack",base|{"disclosure_version":"synthetic-consent.1"},preview_storage=True)
        self.lab.transition(self.actor(self.reviewer),"approve",base,preview_storage=True)
        return ref

    def withdraw_storage(self,ref):
        self.lab.transition(self.actor(self.client),"withdraw",
            {"session_id":self.sid,"purpose":"PREVIEW_STORAGE","evidence_id":ref},preview_storage=True)

    def run_action(self,action,who=None,sid=None,**fields):
        result=self.preview.handle(self.store(),self.actor(who or self.staff),
                                   action,{"session_id":sid or self.sid}|fields)
        RESULT.validate(result)
        return result

    def prepare(self,asset,key=None):
        return self.run_action("prepare",asset_id=asset["asset_id"],request_id=key or str(uuid4()))

    def stored(self):
        with psycopg.connect(self.admin) as con:
            return con.execute("""SELECT count(*) FROM abc_fixture_previews.previews p
                JOIN abc_fixture_previews.jobs j ON j.job_id=p.job_id WHERE j.session_id=%s""",
                (self.sid,)).fetchone()[0]

    @contextmanager
    def server(self,enabled=True):
        v=OIDCVerifier(issuer=appointment.ISS,audience="abc-api",jwks_uri=appointment.ISS+"/keys",
                       jwks_client=appointment.KeyStore(self.secrets.public_key()))
        with create_oidc_pg_http_server(self.store(),v,appointments=self.app,calendar_workspace=True,
                 consent_lab=self.lab,original_custody=self.custody,private_preview=self.preview if enabled else None) as web:
            thread=Thread(target=web.serve_forever,daemon=True)
            thread.start()
            try: yield web.server_port
            finally:
                web.shutdown()
                thread.join(timeout=5)

    def test_no_storage_without_third_purpose_or_verification(self):
        self.grant_both()
        source=self.register()
        with self.assertRaisesRegex(DomainError,"fixture_preview_storage_required"):
            self.prepare(source)
        base={"session_id":self.sid,"purpose":"PREVIEW_STORAGE","evidence_id":str(uuid4())}
        self.lab.transition(self.actor(self.client),"ack",base|{"disclosure_version":"synthetic-consent.1"},preview_storage=True)
        with self.assertRaisesRegex(DomainError,"fixture_preview_storage_required"):
            self.prepare(source)
        self.assertEqual(self.stored(),0)
        with self.server(False) as port:
            self.assertEqual(self.http(port,"/workspace/private-preview.js")[0],404)
            self.assertEqual(self.http(port,URL+"view",{"session_id":self.sid},self.staff)[0],404)
            self.assertEqual(self.http(port,"/_calendar/v1/synthetic-consent/status",
                {"session_id":self.sid,"purpose":"PREVIEW_STORAGE"},self.staff)[0],403)

    def test_private_derived_id_digest_replay_and_original_unchanged(self):
        self.grant_both(); permission=self.storage(); source=self.register()
        initial=self.raw_rows()[0]
        key=str(uuid4())
        with ThreadPoolExecutor(4) as pool:
            jobs=list(pool.map(lambda _:self.prepare(source,key),range(6)))
        self.assertEqual(jobs,[jobs[0]]*6)
        job=jobs[0]["job_id"]
        self.assertEqual(self.stored(),0)
        with ThreadPoolExecutor(4) as pool:
            results=list(pool.map(lambda _:self.run_action("render",job_id=job),range(6)))
        row=results[0]
        self.assertEqual(results,[row]*6)
        self.assertEqual(row["status"],"REVIEW_ONLY")
        self.assertNotEqual(row["preview_id"],source["asset_id"])
        self.assertNotEqual(row["preview_digest"],source["pixel_digest"])
        self.assertEqual(row["source_digest"],source["pixel_digest"])
        self.assertEqual(self.raw_rows(),[initial])
        self.assertEqual(self.stored(),1)
        self.preview=PrivatePreview(self.preview_dsn)
        output=self.run_action("view")
        self.assertEqual(output["preview_id"],row["preview_id"])
        with Image.open(BytesIO(base64.b64decode(output["preview_data_url"].split(",",1)[1]))) as image:
            normalized=b"".join(n.to_bytes(4,"big") for n in image.size)+image.convert("RGB").tobytes()
        self.assertEqual(hashlib.sha256(normalized).hexdigest(),row["preview_digest"])
        self.assertNotIn("preview_data_url",row)
        for user in (self.client,self.reviewer,self.extra_staff,self.reception):
            with self.assertRaisesRegex(DomainError,"fixture_preview_denied"):
                self.run_action("view",who=user,job_id=job)
        self.withdraw_storage(permission)
        self.assertTrue(self.call("read")["is_current"])  # capture and AI remain independently valid
        self.storage()
        with self.assertRaisesRegex(DomainError,"fixture_preview_stale"):
            self.run_action("view",job_id=job)
        self.assertEqual(self.stored(),1)  # private audit retention is not read access

    def test_source_replacement_during_render_discards_the_late_result(self):
        self.grant_both();self.storage();source=self.register()
        job=self.prepare(source)["job_id"]
        def replace_mid_render(pixels):
            answer=compose_verified_preview(pixels)
            self.register("REFERENCE_ALT")
            return answer
        with patch("abc_foundation.synthetic_private_preview.compose_verified_preview",side_effect=replace_mid_render):
            with self.assertRaisesRegex(DomainError,"fixture_preview_stale"):
                self.run_action("render",job_id=job)
        self.assertEqual(self.stored(),0)
        self.assertEqual(len(self.raw_rows()),2)
        with self.assertRaisesRegex(DomainError,"fixture_preview_stale"):
            self.run_action("view",job_id=job)

    def test_withdrawal_during_render_does_not_store_or_display(self):
        self.grant_both();permission=self.storage();source=self.register()
        job=self.prepare(source)["job_id"]
        def revoke_mid_render(pixels):
            answer=compose_verified_preview(pixels)
            self.withdraw_storage(permission)
            return answer
        with patch("abc_foundation.synthetic_private_preview.compose_verified_preview",side_effect=revoke_mid_render):
            with self.assertRaisesRegex(DomainError,"fixture_preview_storage_required"):
                self.run_action("render",job_id=job)
        self.assertEqual(self.stored(),0)
        with self.assertRaisesRegex(DomainError,"fixture_preview_storage_required"):
            self.run_action("view",job_id=job)

    def test_runtime_cannot_read_or_store_arbitrary_pixels(self):
        self.grant_both();self.storage();source=self.register()
        job=self.prepare(source)["job_id"]
        with psycopg.connect(self.preview_dsn) as con:
            for statement in ("SELECT pixels FROM abc_fixture_previews.previews",
                              "SELECT pixels FROM abc_fixture_originals.originals",
                              "UPDATE abc_fixture_previews.previews SET pixels=''",
                              "SET ROLE abc_fixture_preview_broker"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege),con.transaction():
                    con.execute(statement)
            con.execute("SELECT set_config('abc.fixture_subject',%s,true),set_config('abc.fixture_issuer',%s,true)",
                        (self.staff,appointment.ISS))
            with self.assertRaisesRegex(psycopg.errors.RaiseException,"fixture_preview_invalid"),con.transaction():
                con.execute("SELECT * FROM abc_fixture_previews.transact('FINISH',%s,0,NULL,NULL,%s,%s)",
                            (self.sid,job,bytes(196608)))
        self.assertEqual(self.stored(),0)

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set Chromium")
    def test_browser_independent_storage_and_removal_on_revocation(self):
        from playwright.sync_api import expect,sync_playwright
        self.grant_both(); source=self.register()
        with self.server() as port,sync_playwright() as p:
            url=f"http://127.0.0.1:{port}"
            bare=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],args=["--no-sandbox"])
            errors=[]; external=[]
            def open_as(subject):
                ctx=bare.new_context(viewport={"width":390,"height":844},
                        extra_http_headers={"Authorization":self.bearer(subject)})
                page=ctx.new_page()
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.on("request",lambda r:external.append(r.url) if not r.url.startswith(url+"/") else None)
                page.goto(url+"/workspace/consent-lab.html")
                page.locator("#session").fill(self.sid);page.locator("#open button").click()
                expect(page.locator('#status')).to_contain_text("وضعیت خوانده شد")
                return page
            def storage_card(page):
                return page.locator('[data-purpose="PREVIEW_STORAGE"]')
            client,reviewer,staff=[open_as(x) for x in (self.client,self.reviewer,self.staff)]
            staff.locator('#original-custody [data-action="read"]').click()
            panel=staff.locator("#private-preview")
            build=panel.get_by_role("button",name="ساخت پیش‌نمایش")
            build.click()
            expect(panel.get_by_role("status")).to_contain_text("رضایت یا دسترسی معتبر نیست")
            storage_card(client).get_by_role("checkbox").check()
            storage_card(client).get_by_role("button",name="ثبت انتخاب").click()
            expect(storage_card(client).locator("[data-status]")).to_have_attribute("data-status","PENDING_VERIFICATION")
            reviewer.locator("#open button").click()
            storage_card(reviewer).get_by_role("button",name="تأیید شاهد").click()
            expect(storage_card(reviewer).locator("[data-status]")).to_have_attribute("data-status","ACTIVE")
            build.click()
            expect(panel.locator("img")).to_be_visible()
            expect(panel.get_by_role("status")).to_contain_text("اصل تغییر نکرد")
            assert panel.locator("img").evaluate("img => img.naturalWidth === 256")
            self.assertEqual(self.call("read")["asset_id"],source["asset_id"])
            client.locator("#open button").click()
            storage_card(client).get_by_role("button",name="لغو همین مجوز").click()
            expect(panel.locator("img")).to_be_hidden(timeout=12000)
            expect(panel.get_by_role("status")).to_contain_text("رضایت یا دسترسی معتبر نیست")
            self.assertEqual(errors,[])
            self.assertEqual(external,[])
            bare.close()
