"""Client dossier scope, linked history and separate consent purposes."""
import http.client
import json
import os
import unittest
import uuid

import psycopg

import test_salon_appointments_pg as fixture
import test_calendar_workspace as workspace
from abc_foundation.calendar_clients import SEARCH, HISTORY, CHECK
from abc_foundation.store import DomainError


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class ClientWorkspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.SalonAppointments.setUpClass.__func__(cls)
    setUp=fixture.SalonAppointments.setUp
    actor=fixture.SalonAppointments.actor
    make=fixture.SalonAppointments.make
    modify=fixture.SalonAppointments.modify
    server=workspace.CalendarWorkspace.server
    bearer=workspace.CalendarWorkspace.bearer

    def label(self,tenant=None,branch=None,client=None,label="Synthetic Anahita"):
        self.modify("INSERT INTO abc_calendar.client_directory VALUES (%s,%s,%s,%s)",
                    (tenant or self.tenant,branch or self.branch,client or self.customer,label))

    def query(self,term="Anah",who=None):
        return self.app.client_projection(self.actor(who or self.reception),{"branch_id":self.branch,"query":term})

    def history(self,who=None):
        return self.app.client_projection(self.actor(who or self.reception),{
            "branch_id":self.branch,"client_id":self.customer},history=True)

    def send(self,port,path,body,who=None,authorized=True,origin=None):
        headers={"Content-Type":"application/json"}
        if authorized:headers["Authorization"]=self.bearer(who or self.reception)
        if origin:headers["Origin"]=origin
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=6)
        try:
            conn.request("POST",path,json.dumps(body),headers)
            response=conn.getresponse()
            self.assertEqual(response.getheader("Cache-Control"),"no-store")
            return response.status,json.loads(response.read())
        finally:
            conn.close()

    def test_minimal_literal_search_and_two_level_isolation(self):
        self.label()
        self.label(branch=self.other_branch,label="Anah sibling")
        self.label(tenant=self.other_tenant,label="Anah foreign")
        self.label(client=self.extra_customer,label="Anah disabled")
        self.modify("""UPDATE abc_calendar.admitted_clients SET active=false
          WHERE tenant_id=%s AND branch_id=%s AND client_id=%s""",(self.tenant,self.branch,self.extra_customer))
        self.assertEqual(self.query()["items"],[{"client_id":self.customer,"display_name":"Synthetic Anahita"}])
        self.assertEqual(self.query("%%")["items"],[])
        self.assertEqual(self.query("_%")["items"],[])
        self.assertFalse(self.query()["refine"])
        with self.assertRaisesRegex(DomainError,"calendar_client_invalid"):self.query("a")

    def test_history_projects_actual_bookings_excluding_other_branch_and_customer(self):
        self.label()
        record=self.make()
        self.make(self.data|{"branch_id":self.other_branch,"start_at":fixture.LATER["start_at"],
                             "end_at":fixture.LATER["end_at"]},"sister")
        self.make(self.data|{"client_id":self.extra_customer,"specialist_id":self.extra_staff},"extra")
        history=self.history()
        self.assertEqual([r["appointment_id"] for r in history["items"]],[record["appointment_id"]])
        self.assertEqual(set(history["items"][0]),{"appointment_id","service_id","start_at","end_at","timezone","state"})
        self.assertIsNone(history["next"])
        self.assertEqual(history["client"]["display_name"],"Synthetic Anahita")

    def test_revoked_specialist_and_ambiguous_branch_fail_closed(self):
        self.label()
        for who in (self.staff,"no-member"):
            with self.assertRaisesRegex(DomainError,"calendar_client_denied"):self.query(who=who)
            with self.assertRaisesRegex(DomainError,"calendar_client_denied"):self.history(who=who)
        self.modify("""INSERT INTO abc.memberships
          (issuer,subject,tenant_id,branch_id,role,active) VALUES(%s,%s,%s,%s,'SPECIALIST',true)""",
          (fixture.ISS,self.manager,self.other_tenant,self.branch))
        with self.assertRaisesRegex(DomainError,"calendar_client_denied"):self.history(self.manager)
        self.modify("UPDATE abc.memberships SET active=false WHERE subject=%s",(self.reception,))
        with self.assertRaisesRegex(DomainError,"calendar_client_denied"):self.history()

    def test_http_private_bodies_role_and_unsafe_fields(self):
        self.label()
        with self.server() as port:
            query={"branch_id":self.branch,"query":"Anah"}
            self.assertEqual(self.send(port,SEARCH,query)[0],200)
            self.assertEqual(self.send(port,SEARCH,query,authorized=False)[0],401)
            self.assertEqual(self.send(port,SEARCH,query,origin="https://foreign.example.test")[0],403)
            self.assertEqual(self.send(port,SEARCH,query|{"tenant_id":"forged"})[0],400)
            self.assertEqual(self.send(port,HISTORY,{"branch_id":self.branch,"client_id":"unknown"})[0],403)
            self.assertEqual(self.send(port,HISTORY,{"branch_id":self.branch,"client_id":self.customer,"after":"no"})[0],400)

    def test_reader_cannot_mutate_client_name_or_admission(self):
        with psycopg.connect(self.calendar_dsn) as con:
            for stmt in ("UPDATE abc_calendar.client_directory SET display_name='modified'",
                         "UPDATE abc_calendar.admitted_clients SET active=true"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege),con.transaction():con.execute(stmt)

    def test_booking_without_consent_and_separate_exact_session_purpose(self):
        self.label()
        booking=self.make()
        self.assertEqual(self.history()["items"][0]["appointment_id"],booking["appointment_id"])
        sid=uuid.uuid4()
        aid=uuid.uuid4()
        self.modify("""INSERT INTO abc.sessions
          (session_id,tenant_id,branch_id,specialist_id,client_id,state,state_version,created_at,updated_at,last_event_id)
          VALUES (%s,%s,%s,%s,%s,'CREATED',0,now(),now(),%s)""",
          (sid,self.tenant,self.branch,self.staff,self.customer,uuid.uuid4()))
        with self.server() as port:
            cap={"purpose":"CAPTURE","session_id":str(sid)}
            self.assertEqual(self.send(port,CHECK,cap,self.staff)[0],403)
            self.modify("""INSERT INTO abc.consent_evidence
              (consent_id,tenant_id,branch_id,session_id,client_id,status,purpose,evidence_digest,disclosure_version,
               retention_policy_id)
              VALUES(%s,%s,%s,%s,%s,'PENDING_VERIFICATION',ARRAY['CAPTURE'],%s,'synthetic-v1','synthetic')""",
              (aid,self.tenant,self.branch,sid,self.customer,"a"*64))
            self.assertEqual(self.send(port,CHECK,cap,self.staff)[0],403)
            self.modify("""UPDATE abc.consent_evidence SET status='ACTIVE',verified_at=now(),
              valid_until=now()+interval '1 hour' WHERE consent_id=%s""",(aid,))
            self.assertEqual(self.send(port,CHECK,cap,self.staff),
              (200,{"purpose":"CAPTURE","evidence_verified":True,"execution_authorized":False}))
            self.assertEqual(self.send(port,CHECK,cap|{"purpose":"AI_PROCESSING"},self.staff)[0],403)
            self.assertEqual(self.send(port,CHECK,cap|{"purpose":"MARKETING"},self.staff)[0],403)
            self.assertEqual(self.send(port,CHECK,cap,self.extra_staff)[0],403)
            self.assertEqual(self.send(port,CHECK,cap|{"session_id":str(uuid.uuid4())},self.staff)[0],403)
            self.modify("UPDATE abc.consent_evidence SET status='WITHDRAWN',revoked_at=now() WHERE consent_id=%s",(aid,))
            self.assertEqual(self.send(port,CHECK,cap,self.staff)[0],403)
            fresh=uuid.uuid4()
            self.modify("""INSERT INTO abc.consent_evidence
              (consent_id,tenant_id,branch_id,session_id,client_id,status,purpose,evidence_digest,disclosure_version,retention_policy_id)
              VALUES(%s,%s,%s,%s,%s,'PENDING_VERIFICATION',ARRAY['CAPTURE'],%s,'synthetic-v1','synthetic')""",
              (fresh,self.tenant,self.branch,sid,self.customer,"b"*64))
            self.modify("UPDATE abc.consent_evidence SET status='EXPIRED' WHERE consent_id=%s",(fresh,))
            self.assertEqual(self.send(port,CHECK,cap,self.staff)[0],403)

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set explicit browser executable")
    def test_clients_navigation_search_and_history_in_two_languages(self):
        from playwright.sync_api import expect,sync_playwright
        self.label(label="آناهیتا آزمایشی")
        self.make()
        with self.server() as port,sync_playwright() as p:
            origin=f"http://127.0.0.1:{port}"
            browser=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],
                args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu"])
            ctx=browser.new_context(viewport={"width":390,"height":844},
                        extra_http_headers={"Authorization":self.bearer(self.reception)})
            page=ctx.new_page()
            seen=[]
            page.on("request",lambda r:seen.append(r.url))
            page.goto(origin+"/workspace/#calendar")
            page.locator('[data-nav="clients"]:visible').first.click()
            directory=page.locator(".customer-directory")
            directory.locator("select").first.select_option(self.branch)
            directory.get_by_role("searchbox").fill("آناهیتا")
            directory.get_by_role("button",name="جست‌وجوی مشتری").click()
            directory.get_by_role("button",name="انتخاب آناهیتا آزمایشی").click()
            expect(directory.locator(".customer-history li")).to_have_count(1)
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.set_viewport_size({"width":1440,"height":900})
            page.locator('[data-act="lang"]:visible').first.click()
            expect(directory.get_by_role("heading",name="Customer records")).to_be_visible()
            expect(directory.locator(".customer-history li")).to_contain_text("Confirmed")
            self.assertTrue(all(u.startswith(origin+"/") and self.customer not in u and "query=" not in u for u in seen))
            ctx.close();browser.close()
