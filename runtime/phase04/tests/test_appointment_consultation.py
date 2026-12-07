"""Local appointment-to-consultation boundary, with genuine OIDC and PG."""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
import unittest

import psycopg
from jsonschema import Draft202012Validator, FormatChecker

from abc_foundation.oidc import Principal
from abc_foundation.pg_store import PostgresStore
import test_calendar_workspace as workspace
import test_salon_appointments_pg as fixture

VALIDATE=Draft202012Validator(json.loads((fixture.CONTRACT/"schemas/session.schema.json").read_text()),
                              format_checker=FormatChecker())


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class AppointmentConsultation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.SalonAppointments.setUpClass.__func__(cls)

    setUp=fixture.SalonAppointments.setUp
    actor=fixture.SalonAppointments.actor
    make=fixture.SalonAppointments.make
    modify=fixture.SalonAppointments.modify
    failed=fixture.SalonAppointments.failed
    server=workspace.CalendarWorkspace.server
    bearer=workspace.CalendarWorkspace.bearer

    def booked(self):
        row=self.make()
        return row, {"branch_id":row["branch_id"],"appointment_id":row["appointment_id"],
                     "scope":"IN_SALON_SHARED_SCREEN"}

    @staticmethod
    def store():
        return PostgresStore(os.environ["ABC_TEST_PG_DSN"])

    def consult(self,body,actor=None,key="calendar-consult-1"):
        return self.store().create(actor or self.actor(self.staff),body,key,bind_appointment=True)

    def counts(self):
        with psycopg.connect(self.admin) as con:
            return tuple(con.execute("SELECT count(*) FROM abc."+name+" WHERE tenant_id=%s",
              (self.tenant,)).fetchone()[0] for name in ("sessions","outbox","eng01_create_audit","consent_evidence"))

    def test_frozen_contract_canonical_binding_and_atomic_replay(self):
        row,body=self.booked()
        with ThreadPoolExecutor(5) as pool:
            replies=list(pool.map(lambda _:self.consult(body),range(8)))
        session=replies[0]
        VALIDATE.validate(session)
        self.assertEqual(replies,[session]*8)
        for k in ("tenant_id","branch_id","appointment_id","client_id","service_id","specialist_id"):
            self.assertEqual(session[k],row[k])
        self.assertEqual(session["state"],"CREATED")
        self.assertEqual(session,self.consult(body|{"client_id":row["client_id"],"service_id":row["service_id"]}))
        second=self.make(data=self.data|fixture.LATER,key="second-booking")
        self.failed("idempotency_payload_conflict",lambda:self.consult(body|{"appointment_id":second["appointment_id"]}))
        self.assertEqual(self.store().get(self.actor(self.staff),session["session_id"]),session)
        self.assertFalse(self.store().has_verified_consent(self.actor(self.staff),session["session_id"],"CAPTURE"))
        self.assertEqual(self.counts(),(1,1,1,0))

    def test_wrong_references_specialist_issuer_and_tenant_denied(self):
        _,body=self.booked()
        deny="consultation_appointment_unavailable"
        for change in ({"branch_id":self.other_branch},{"service_id":"other"},
                       {"client_id":self.extra_customer},{"appointment_id":"00000000-0000-0000-0000-000000000000"}):
            self.failed(deny,lambda:self.consult(body|change))
        self.failed(deny,lambda:self.consult(body,self.actor(self.extra_staff)))
        self.failed("branch_not_authorized_or_ambiguous",lambda:self.consult(body,self.actor(self.reception)))
        second_issuer="https://another-issuer.example.test"
        self.modify("INSERT INTO abc.memberships VALUES(%s,%s,%s,%s,'SPECIALIST',true)",
                    (second_issuer,self.staff,self.tenant,self.branch))
        self.failed(deny,lambda:self.consult(body,Principal(subject=self.staff,issuer=second_issuer)))
        foreign="only-other-tenant"
        self.modify("INSERT INTO abc.memberships VALUES(%s,%s,%s,%s,'SPECIALIST',true)",
                    (fixture.ISS,foreign,self.other_tenant,self.branch))
        self.failed(deny,lambda:self.consult(body,self.actor(foreign)))
        self.assertEqual(self.counts(),(0,0,0,0))

    def test_later_ineligibility_blocks_replay_without_granting_consent(self):
        row,body=self.booked()
        self.consult(body)
        deny="consultation_appointment_unavailable"
        self.modify("UPDATE abc_calendar.admitted_clients SET active=false WHERE tenant_id=%s AND branch_id=%s AND client_id=%s",
                    (self.tenant,self.branch,row["client_id"]))
        self.failed(deny,lambda:self.consult(body))
        self.modify("UPDATE abc_calendar.admitted_clients SET active=true WHERE tenant_id=%s AND branch_id=%s AND client_id=%s",
                    (self.tenant,self.branch,row["client_id"]))
        self.modify("UPDATE abc_calendar.appointments SET state='CANCELLED' WHERE appointment_id=%s",(row["appointment_id"],))
        self.failed(deny,lambda:self.consult(body))
        self.assertEqual(self.counts(),(1,1,1,0))

    def test_runtime_cannot_assume_reader_or_write_media_consent(self):
        with self.store()._connect() as con:
            for statement in ("SET ROLE abc_calendar_consult_reader","SELECT * FROM abc_calendar.appointments",
                              "UPDATE abc.consent_evidence SET status='ACTIVE'","DELETE FROM abc.sessions"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege),con.transaction():
                    con.execute(statement)

    def test_http_requires_identity_workload_and_refuses_consent_or_capture(self):
        _,body=self.booked()
        with self.server() as port:
            def post(path,payload,who=None):
                header={"Content-Type":"application/json","Idempotency-Key":"consult-http-1","X-Expected-State-Version":"0"}
                if who:header["Authorization"]=self.bearer(who)
                con=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
                try:
                    con.request("POST",path,json.dumps(payload),header)
                    r=con.getresponse()
                    self.assertEqual(r.getheader("Cache-Control"),"no-store")
                    return r.status,json.loads(r.read())
                finally:
                    con.close()
            self.assertEqual(post("/v1/consultations",body)[0],401)
            self.assertEqual(post("/v1/consultations",body,self.reception)[0],403)
            self.assertEqual(post("/v1/consultations",body|{"appointment_id":"bad"},self.staff)[0],400)
            status,session=post("/v1/consultations",body,self.staff)
            self.assertEqual(status,200); VALIDATE.validate(session)
            sid=session["session_id"]
            self.assertEqual(post("/v1/consultations/"+sid+"/consents",{"purpose":["CAPTURE"]},self.staff)[0],501)
            self.assertEqual(post("/v1/consultations/"+sid+"/media",{},self.staff)[0],403)
            self.assertEqual(post("/_calendar/v1/consent-check",{"purpose":"CAPTURE","session_id":sid},self.staff)[0],403)
            self.modify("""INSERT INTO abc.eng14_tenant_workload_mode
                (tenant_id,managed_required,activated_at,activated_by) VALUES (%s,true,now(),'synthetic')""",(self.tenant,))
            self.assertEqual(post("/v1/consultations",body,self.staff)[0],403)
            self.assertEqual(self.counts(),(1,1,1,0))

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set Chromium")
    def test_browser_assigned_specialist_opens_agenda_and_replays_after_reload(self):
        from playwright.sync_api import expect, sync_playwright
        _,body=self.booked()
        with self.server() as port,sync_playwright() as p:
            origin=f"http://127.0.0.1:{port}"
            browser=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],args=["--no-sandbox"])
            ctx=browser.new_context(viewport={"width":390,"height":844},
                 extra_http_headers={"Authorization":self.bearer(self.staff)})
            page=ctx.new_page()
            work=[]
            def track(route):
                work.append((route.request.headers["idempotency-key"],route.request.post_data))
                if len(work)==1:
                    self.assertEqual(route.fetch().status,200)
                    route.abort()
                else:
                    route.continue_()
            page.route("**/v1/consultations",track)
            for i in range(2):
                page.goto(origin+"/workspace/#calendar")
                panel=page.locator(".calendar-agenda")
                panel.locator('[name="branch"]').fill(self.branch)
                panel.locator('[name="day"]').fill("2031-03-20")
                panel.locator("button[type=submit]").click()
                panel.get_by_role("button",name="بازکردن نوبت").click()
                start=page.get_by_role("button",name="آماده‌کردن مشاوره برای همین نوبت")
                start.click()
                message="پاسخ قطعی نرسید" if i==0 else "مشاوره به همین نوبت متصل شد"
                expect(page.locator(".calendar-result [role=status]")).to_contain_text(message)
            self.assertEqual(len(work),2)
            self.assertEqual(work[0],work[1])
            self.assertEqual(json.loads(work[1][1]),body)
            expect(page.locator(".calendar-result [role=status]")).to_contain_text("رضایت ثبت نمی‌کند")
            self.assertEqual(self.counts(),(1,1,1,0))
            ctx.close()
            browser.close()
