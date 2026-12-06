"""Contract, transaction and browser tests for frozen createClient."""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
from pathlib import Path
import unittest

import psycopg
from jsonschema import Draft202012Validator, FormatChecker

import test_salon_appointments_pg as fixture
import test_calendar_workspace as workspace
from abc_foundation.store import DomainError

PATH="/v1/clients"
CONTRACT=Path(__file__).resolve().parents[3]/"contracts/v1/schemas/client.schema.json"
VALIDATE=Draft202012Validator(json.loads(CONTRACT.read_text()),format_checker=FormatChecker())


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class ClientRegistration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.SalonAppointments.setUpClass.__func__(cls)
    setUp=fixture.SalonAppointments.setUp
    actor=fixture.SalonAppointments.actor
    modify=fixture.SalonAppointments.modify
    server=workspace.CalendarWorkspace.server
    bearer=workspace.CalendarWorkspace.bearer

    def registration_body(self,name="New Client Test"):
        return {"branch_id":self.branch,"display_name":name}

    def register(self,key="reg-1",body=None,who=None):
        return self.app.register_client(self.actor(who or self.reception),body or self.registration_body(),key)

    def amount(self):
        with psycopg.connect(self.admin) as con:
            counts=tuple(con.execute("SELECT count(*) FROM abc_calendar."+t+" WHERE tenant_id=%s AND branch_id=%s",
                              (self.tenant,self.branch)).fetchone()[0]
                         for t in ("client_directory","admitted_clients","registration_receipts","appointments"))
            consents=con.execute("SELECT count(*) FROM abc.consent_evidence WHERE tenant_id=%s AND branch_id=%s",
                                 (self.tenant,self.branch)).fetchone()[0]
        return counts+(consents,)

    def test_contract_and_atomic_visibility_in_directory_and_booking(self):
        obj=self.register(body=self.registration_body("مشتری آزمایشی")|{"preferred_language":"fa"})
        VALIDATE.validate(obj)
        self.assertEqual(obj["preferred_language"],"fa")
        self.assertEqual(obj["record_version"],0)
        self.assertEqual(self.amount(),(1,4,1,0,0))
        lookup=self.app.client_projection(self.actor(self.reception),
             {"branch_id":self.branch,"query":"آزمایشی"})
        self.assertEqual(lookup["items"],[{"client_id":obj["client_id"],"display_name":obj["display_name"]}])
        booked=self.app.create(self.actor(self.reception),self.data_for(obj),"register-book-1")
        profile=self.app.client_projection(self.actor(self.reception),
             {"branch_id":self.branch,"client_id":obj["client_id"]},history=True)
        self.assertEqual(profile["items"][0]["appointment_id"],booked["appointment_id"])
        self.assertEqual(self.amount(),(1,4,1,1,0))

    def data_for(self,obj):
        return self.data_fixture()|{"client_id":obj["client_id"]}

    def data_fixture(self):
        return {"branch_id":self.branch,"service_id":"haircut","client_id":self.customer,
                "specialist_id":self.staff,"start_at":fixture.START,"end_at":fixture.END}

    def test_concurrent_replays_namesakes_and_conflict(self):
        with ThreadPoolExecutor(5) as pool:
            attempts=list(pool.map(lambda _:self.register(), range(8)))
        self.assertTrue(all(x==attempts[0] for x in attempts))
        self.assertEqual(self.amount(),(1,4,1,0,0))
        with self.assertRaisesRegex(DomainError,"client_registration_conflict"):
            self.register(body=self.registration_body("Different Customer"))
        second=self.register("different-intent")
        VALIDATE.validate(second)
        self.assertNotIn("preferred_language",second)
        self.assertNotEqual(second["client_id"],attempts[0]["client_id"])
        self.assertEqual(self.amount(),(2,5,2,0,0))

    def test_revoked_or_ambiguous_branch_cannot_create_or_replay(self):
        self.register()
        self.modify("UPDATE abc.memberships SET active=false WHERE subject=%s",(self.reception,))
        for who in (self.reception,self.staff,"non-member"):
            with self.assertRaisesRegex(DomainError,"client_registration_denied"):self.register(who=who)
        self.modify("""INSERT INTO abc.memberships
           (issuer,subject,tenant_id,branch_id,role,active) VALUES (%s,%s,%s,%s,'SPECIALIST',true)""",
           (fixture.ISS,self.manager,self.other_tenant,self.branch))
        with self.assertRaisesRegex(DomainError,"client_registration_denied"):self.register(who=self.manager)
        self.assertEqual(self.amount(),(1,4,1,0,0))

    def test_receipt_failure_rolls_back_all_rows_and_runtime_is_least_privilege(self):
        self.modify("""CREATE FUNCTION abc_calendar.reject_registration_test() RETURNS trigger
          LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic_receipt_failure'; END $$""")
        self.modify("""CREATE TRIGGER test_reject_client_receipt BEFORE INSERT ON abc_calendar.registration_receipts
          FOR EACH ROW WHEN (NEW.request_key='test-receipt-failure') EXECUTE FUNCTION abc_calendar.reject_registration_test()""")
        try:
            with self.assertRaisesRegex(psycopg.errors.RaiseException,"synthetic_receipt_failure"):
                self.register("test-receipt-failure")
            self.assertEqual(self.amount(),(0,3,0,0,0))
        finally:
            self.modify("DROP TRIGGER test_reject_client_receipt ON abc_calendar.registration_receipts")
            self.modify("DROP FUNCTION abc_calendar.reject_registration_test()")
        with psycopg.connect(self.calendar_dsn) as con:
            for st in ("SET ROLE abc_calendar_registrar","SELECT * FROM abc_calendar.registration_receipts",
                       "UPDATE abc_calendar.admitted_clients SET active=true",
                       "UPDATE abc_calendar.client_directory SET display_name='Other'"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege),con.transaction():con.execute(st)
        self.register("test-receipt-failure")
        self.assertEqual(self.amount(),(1,4,1,0,0))

    def test_http_contract_and_privacy(self):
        with self.server() as port:
            def post(payload,key=None,token=None,origin=None):
                headers={"Content-Type":"application/json"}
                if key:headers["Idempotency-Key"]=key
                if token:headers["Authorization"]=token
                if origin:headers["Origin"]=origin
                con=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
                try:
                    con.request("POST",PATH,json.dumps(payload),headers)
                    r=con.getresponse()
                    self.assertEqual(r.getheader("Cache-Control"),"no-store")
                    return r.status,json.loads(r.read())
                finally:
                    con.close()
            token=self.bearer(self.reception)
            self.assertEqual(post(self.registration_body(),"k")[0],401)
            self.assertEqual(post(self.registration_body(),token=token)[0],400)
            self.assertEqual(post(self.registration_body(),"k",token,origin="https://wrong.example.test")[0],403)
            for body in (self.registration_body()|{"consent":True},self.registration_body()|{"preferred_language":None},
                         self.registration_body("abc\u202edef"),self.registration_body("   "),self.registration_body()|{"tenant_id":self.other_tenant}):
                self.assertEqual(post(body,"bad",token)[0],400)
            status,record=post(self.registration_body(),"k",token)
            self.assertEqual(status,200)
            VALIDATE.validate(record)
            self.assertEqual(post(self.registration_body(),"k",token),(200,record))
            self.assertEqual(self.amount(),(1,4,1,0,0))

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set explicit Chromium executable")
    def test_browser_new_customer_lost_reply_and_linked_booking(self):
        from playwright.sync_api import expect,sync_playwright
        with self.server() as port,sync_playwright() as p:
            origin=f"http://127.0.0.1:{port}"
            browser=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],
                args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu"])
            ctx=browser.new_context(viewport={"width":390,"height":844},
                                    extra_http_headers={"Authorization":self.bearer(self.reception)})
            page=ctx.new_page()
            seen=[];attempts=[]
            page.on("request",lambda r:seen.append(r.url))
            name="مشتری تازه آزمایشی"
            def response_loss(route):
                attempts.append((route.request.headers["idempotency-key"],route.request.post_data))
                if len(attempts)==1:
                    self.assertEqual(route.fetch().status,200)
                    route.abort()
                else:route.continue_()
            page.route(origin+PATH,response_loss)
            page.goto(origin+"/workspace/#calendar")
            pick=page.locator(".calendar-picker")
            pick.locator('[name="branch"]').select_option(self.branch)
            pick.locator('[name="service"]').select_option("haircut")
            pick.locator('[name="day"]').fill("2031-03-20")
            pick.locator('[name="staff"]').select_option(self.staff)
            pick.locator('[name="slot"]').select_option("2031-03-20T06:30:00.000000Z")
            widget=pick.locator(".customer-widget")
            widget.locator("summary").click()
            widget.locator("[data-registration-name]").fill(name)
            widget.locator("[data-registration-language]").select_option("fa")
            widget.get_by_role("button",name="ثبت پرونده").click()
            expect(widget.locator(".registration-status")).to_contain_text("نتیجه نامشخص")
            self.assertEqual(self.amount(),(1,4,1,0,0))
            expect(widget.locator("[data-registration-name]")).to_be_disabled()
            widget.get_by_role("button",name="تکرار همان ثبت").click()
            expect(widget.locator(".registration-done")).to_contain_text("پرونده ثبت شد")
            expect(widget).to_contain_text(name)
            self.assertEqual(len(attempts),2)
            self.assertEqual(attempts[0],attempts[1])
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            confirm=pick.get_by_role("button",name="تأیید و ثبت نوبت")
            expect(confirm).to_be_enabled()
            confirm.click()
            expect(page.locator(".calendar-agenda li")).to_have_count(1)
            expect(widget.locator(".customer-history li")).to_have_count(1)
            self.assertEqual(self.amount(),(1,4,1,1,0))
            page.set_viewport_size({"width":1440,"height":900})
            page.locator('[data-act="lang"]:visible').first.click()
            page.locator('[data-nav="clients"]:visible').first.click()
            directory=page.locator(".customer-directory")
            directory.locator("select").first.select_option(self.branch)
            expect(directory.get_by_text("Register new customer")).to_be_visible()
            directory.locator('input[type="search"]').fill("مشتری تازه")
            directory.get_by_role("button",name="Find customer").click()
            directory.get_by_role("button",name="Select "+name).click()
            expect(directory.locator(".customer-history li")).to_contain_text("Confirmed")
            self.assertTrue(all(url.startswith(origin+"/") and "query=" not in url for url in seen))
            ctx.close();browser.close()
