"""Verify the independent synthetic ceremony without touching canonical media authority."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import http.client
import json
import os
import secrets
from threading import Thread
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from abc_foundation.consent_lab import ConsentLab, DISCLOSURE, PATH
from abc_foundation.http_api import create_oidc_pg_http_server
from abc_foundation.oidc import OIDCVerifier
from abc_foundation.store import DomainError
import test_appointment_consultation as earlier
import test_calendar_workspace as workspace
import test_salon_appointments_pg as fixture


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class SyntheticConsentLab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.SalonAppointments.setUpClass.__func__(cls)
        login="consent_ci_"+uuid4().hex[:12]
        password=secrets.token_urlsafe(24)
        name=sql.Identifier(login)
        with psycopg.connect(cls.admin) as con:
            con.execute(sql.SQL("CREATE ROLE {} LOGIN INHERIT NOSUPERUSER NOBYPASSRLS PASSWORD {}").format(
                name,sql.Literal(password)))
            con.execute(sql.SQL("GRANT abc_consent_lab_runtime TO {}").format(name))
        def cleanup():
            with psycopg.connect(cls.admin) as con:
                con.execute(sql.SQL("DROP ROLE {}").format(name))
        cls.addClassCleanup(cleanup)
        args=conninfo_to_dict(cls.admin)
        args.update(user=login,password=password)
        cls.lab_dsn=make_conninfo(**args)

    actor=fixture.SalonAppointments.actor
    make=fixture.SalonAppointments.make
    modify=fixture.SalonAppointments.modify
    bearer=workspace.CalendarWorkspace.bearer
    consult=earlier.AppointmentConsultation.consult
    booked=earlier.AppointmentConsultation.booked
    store=staticmethod(earlier.AppointmentConsultation.store)

    def setUp(self):
        fixture.SalonAppointments.setUp(self)
        self.client="consent-lab-client-"+uuid4().hex
        self.reviewer="consent-lab-reviewer-"+uuid4().hex
        self.lab=ConsentLab(self.lab_dsn)
        first=self.booked()[1]
        second=first|{"appointment_id":self.make(self.data|fixture.LATER,"book-second")["appointment_id"]}
        sessions=[self.consult(first),self.consult(second,key="calendar-consult-2")]
        self.sid,self.second=[s["session_id"] for s in sessions]
        for session in sessions:
            self.modify("""INSERT INTO abc_consent_lab.bindings
              (session_id,tenant_id,branch_id,client_id,specialist,client_actor,reviewer)
              VALUES(%s,%s,%s,%s,%s,%s,%s)""",
              (session["session_id"],self.tenant,self.branch,self.customer,self.staff,self.client,self.reviewer))

    def cmd(self,act,who,*,sid=None,purpose="CAPTURE",ref=None,disclosure=DISCLOSURE):
        data={"session_id":sid or self.sid,"purpose":purpose}
        if ref is not None: data["evidence_id"]=ref
        if act=="ack": data["disclosure_version"]=disclosure
        return self.lab.transition(self.actor(who),act,data,check=act=="check")

    def canon(self):
        with psycopg.connect(self.admin) as con:
            return con.execute("SELECT count(*) FROM abc.consent_evidence WHERE session_id=%s",(self.sid,)).fetchone()[0]

    def audit(self,ref):
        with psycopg.connect(self.admin) as con:
            return con.execute("SELECT action,actor FROM abc_consent_lab.audit WHERE evidence_id=%s ORDER BY at",(ref,)).fetchall()

    @contextmanager
    def server(self,laboratory=True):
        verifier=OIDCVerifier(issuer=fixture.ISS,audience="abc-api",jwks_uri=fixture.ISS+"/keys",
                              jwks_client=fixture.KeyStore(self.secrets.public_key()))
        with create_oidc_pg_http_server(self.store(),verifier,appointments=self.app,calendar_workspace=True,
                                       consent_lab=self.lab if laboratory else None) as server:
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try: yield server.server_port
            finally:
                server.shutdown()
                thread.join(timeout=5)

    def test_independent_idempotent_review_and_scope(self):
        ref=str(uuid4())
        with ThreadPoolExecutor(5) as pool:
            responses=list(pool.map(lambda _:self.cmd("ack",self.client,ref=ref),range(8)))
        self.assertEqual(responses,[responses[0]]*8)
        self.assertEqual(responses[0]["status"],"PENDING_VERIFICATION")
        self.assertFalse(responses[0]["evidence_verified"])
        for who in (self.client,self.staff,self.reception,self.extra_staff):
            with self.assertRaisesRegex(DomainError,"consent_lab_denied"):
                self.cmd("approve",who,ref=ref)
        with self.assertRaisesRegex(DomainError,"consent_lab_conflict"):
            self.cmd("approve",self.reviewer,sid=self.second,ref=ref)
        with self.assertRaisesRegex(DomainError,"consent_lab_conflict"):
            self.cmd("approve",self.reviewer,purpose="AI_PROCESSING",ref=ref)
        out=self.cmd("approve",self.reviewer,ref=ref)
        self.assertEqual(out,self.cmd("approve",self.reviewer,ref=ref))
        self.assertEqual(self.audit(ref),[("ACK",self.client),("APPROVE",self.reviewer)])
        for kwargs in ({"purpose":"AI_PROCESSING"},{"sid":self.second}):
            with self.assertRaisesRegex(DomainError,"verified_purpose_consent_required"):
                self.cmd("check",self.staff,**kwargs)
        self.assertEqual(self.cmd("check",self.staff),
            {"purpose":"CAPTURE","evidence_verified":True,"execution_authorized":False})
        self.assertEqual(self.canon(),0)
        self.assertFalse(self.store().has_verified_consent(self.actor(self.staff),self.sid,"CAPTURE"))

    def test_rejected_expired_withdrawn_and_tampered_evidence(self):
        ref=str(uuid4())
        self.cmd("ack",self.client,ref=ref)
        self.cmd("reject",self.reviewer,ref=ref)
        with self.assertRaisesRegex(DomainError,"consent_lab_conflict"): self.cmd("approve",self.reviewer,ref=ref)
        ref=str(uuid4())
        self.cmd("ack",self.client,ref=ref)
        self.modify("UPDATE abc_consent_lab.evidence SET digest=decode(repeat('aa',32),'hex') WHERE evidence_id=%s",(ref,))
        with self.assertRaisesRegex(DomainError,"consent_lab_denied"):self.cmd("approve",self.reviewer,ref=ref)
        self.modify("UPDATE abc_consent_lab.evidence SET ack_at=now()-interval '20 minutes' WHERE evidence_id=%s",(ref,))
        self.assertEqual(self.cmd("status",self.reviewer)["status"],"EXPIRED")
        with self.assertRaisesRegex(DomainError,"consent_lab_conflict"):self.cmd("approve",self.reviewer,ref=ref)
        photo,ai=str(uuid4()),str(uuid4())
        for p,evidence in (("CAPTURE",photo),("AI_PROCESSING",ai)):
            self.cmd("ack",self.client,purpose=p,ref=evidence)
            self.cmd("approve",self.reviewer,purpose=p,ref=evidence)
        self.cmd("withdraw",self.client,ref=photo)
        self.assertEqual(self.cmd("withdraw",self.client,ref=photo)["status"],"WITHDRAWN")
        with self.assertRaisesRegex(DomainError,"verified_purpose_consent_required"):self.cmd("check",self.staff)
        self.assertTrue(self.cmd("check",self.staff,purpose="AI_PROCESSING")["evidence_verified"])
        self.modify("UPDATE abc_consent_lab.evidence SET valid_until=now()-interval '1 second' WHERE evidence_id=%s",(ai,))
        with self.assertRaisesRegex(DomainError,"verified_purpose_consent_required"):
            self.cmd("check",self.staff,purpose="AI_PROCESSING")
        self.assertEqual(self.canon(),0)

    def test_roles_disclosure_and_membership_fail_closed(self):
        ref=str(uuid4())
        for who in (self.staff,self.reviewer,self.reception):
            with self.assertRaisesRegex(DomainError,"consent_lab_denied"):self.cmd("ack",who,ref=ref)
        with self.assertRaisesRegex(DomainError,"consent_lab_invalid"):
            self.cmd("ack",self.client,ref=ref,disclosure="unknown-version")
        with psycopg.connect(self.lab_dsn) as con:
            for op in ("SET ROLE abc_consent_lab_broker","SELECT * FROM abc_consent_lab.bindings",
                       "UPDATE abc_consent_lab.evidence SET status='ACTIVE'","INSERT INTO abc.consent_evidence DEFAULT VALUES"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege),con.transaction():
                    con.execute(op)
        self.cmd("ack",self.client,ref=ref)
        self.cmd("approve",self.reviewer,ref=ref)
        self.modify("UPDATE abc.memberships SET active=false WHERE subject=%s",(self.staff,))
        with self.assertRaisesRegex(DomainError,"consent_lab_denied"):self.cmd("check",self.staff)
        self.modify("UPDATE abc_consent_lab.bindings SET enabled=false WHERE session_id=%s",(self.sid,))
        with self.assertRaisesRegex(DomainError,"consent_lab_denied"):self.cmd("status",self.client)

    def http(self,port,path,body=None,who=None):
        headers={"Content-Type":"application/json","X-Expected-State-Version":"0"}
        if who: headers["Authorization"]=self.bearer(who)
        c=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
        try:
            c.request("GET" if body is None else "POST",path,json.dumps(body) if body is not None else None,headers)
            res=c.getresponse()
            self.assertEqual(res.getheader("Cache-Control"),"no-store")
            return res.status,res.read()
        finally: c.close()

    def test_explicit_opt_in_and_real_media_boundary(self):
        ref=str(uuid4())
        self.cmd("ack",self.client,ref=ref)
        self.cmd("approve",self.reviewer,ref=ref)
        body={"session_id":self.sid,"purpose":"CAPTURE"}
        with self.server(False) as port:
            self.assertEqual(self.http(port,"/workspace/consent-lab.html")[0],404)
            self.assertEqual(self.http(port,PATH+"status",body,self.client)[0],404)
            self.assertEqual(self.http(port,"/_calendar/v1/consent-check",body,self.staff)[0],403)
        with self.server() as port:
            self.assertEqual(self.http(port,PATH+"status",body)[0],401)
            self.assertEqual(self.http(port,"/workspace/consent-lab.html")[0],200)
            s,data=self.http(port,"/_calendar/v1/consent-check",body,self.staff)
            self.assertEqual(s,200)
            self.assertIs(json.loads(data)["execution_authorized"],False)
            self.assertEqual(self.http(port,"/v1/consultations/"+self.sid+"/media",{},self.staff)[0],403)
            self.assertEqual(self.http(port,"/v1/consultations/"+self.sid+"/consents",{},self.staff)[0],501)

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set Chromium")
    def test_browser_client_reviewer_specialist_and_instant_revocation(self):
        from playwright.sync_api import expect,sync_playwright
        with self.server() as port,sync_playwright() as p:
            origin=f"http://127.0.0.1:{port}"
            b=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],args=["--no-sandbox"])
            errors=[]
            def open_for(who):
                ctx=b.new_context(viewport={"width":390,"height":844},extra_http_headers={"Authorization":self.bearer(who)})
                page=ctx.new_page()
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.on("request",lambda r:errors.append(r.url) if not r.url.startswith(origin+"/") else None)
                page.goto(origin+"/workspace/consent-lab.html")
                select(page,self.sid)
                expect(page.locator("html")).to_have_attribute("dir","rtl")
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                return page
            def select(page,sid):
                page.locator("#session").fill(sid)
                refresh(page)
            def refresh(page):
                page.locator("#open button").click()
                expect(page.locator("#status")).to_have_text("وضعیت خوانده شد.")
            def card(page,purpose="CAPTURE"):
                return page.locator(f'[data-purpose="{purpose}"]')
            def approve(page,p):
                refresh(page);card(page,p).get_by_role("button",name="تأیید شاهد").click()
                expect(card(page,p).locator("[data-status]")).to_have_attribute("data-status","ACTIVE")
            def choose(page,p):
                card(page,p).get_by_role("checkbox").check()
                card(page,p).get_by_role("button",name="ثبت انتخاب").click()
                expect(card(page,p).locator("[data-status]")).to_have_attribute("data-status","PENDING_VERIFICATION")
            def check(page,p,expected):
                card(page,p).get_by_role("button",name="بررسی اعتبار").click()
                expect(page.locator("#status")).to_contain_text(expected)
            client,reviewer,staff=[open_for(x) for x in (self.client,self.reviewer,self.staff)]
            choose(client,"CAPTURE")
            check(staff,"CAPTURE","معتبر نیست")
            approve(reviewer,"CAPTURE")
            check(staff,"CAPTURE","شاهد معتبر آزمایشی است")
            check(staff,"AI_PROCESSING","معتبر نیست")
            choose(client,"AI_PROCESSING")
            approve(reviewer,"AI_PROCESSING")
            refresh(client)
            card(client).get_by_role("button",name="لغو همین مجوز").click()
            expect(card(client).locator("[data-status]")).to_have_attribute("data-status","WITHDRAWN")
            # Keep the specialist page open: authority must be rechecked, not cached.
            check(staff,"CAPTURE","معتبر نیست")
            expect(card(staff).locator("[data-status]")).to_have_attribute("data-status","WITHDRAWN")
            check(staff,"AI_PROCESSING","شاهد معتبر آزمایشی است")
            select(staff,self.second)
            check(staff,"AI_PROCESSING","معتبر نیست")
            self.assertEqual(self.canon(),0)
            self.assertEqual(errors,[])
            b.close()
