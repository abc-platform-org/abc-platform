"""Scoped calendar agenda with disposable PostgreSQL and authenticated browser."""
from datetime import datetime, timedelta
import http.client
import json
import os
import unittest
from urllib.parse import urlencode

import psycopg

import test_calendar_workspace as workspace
import test_salon_appointments_pg as fixture
from abc_foundation.calendar_agenda import PATH
from abc_foundation.store import DomainError


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class BranchAgenda(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.SalonAppointments.setUpClass.__func__(cls)

    setUp=fixture.SalonAppointments.setUp
    actor=fixture.SalonAppointments.actor
    make=fixture.SalonAppointments.make
    modify=fixture.SalonAppointments.modify
    server=workspace.CalendarWorkspace.server
    bearer=workspace.CalendarWorkspace.bearer

    def agenda(self,branch=None,day="2031-03-20",who=None,after=None):
        return self.app.agenda(self.actor(who),branch or self.branch,day,after)

    def test_branch_and_tenant_isolation_and_minimal_projection(self):
        first=self.make()
        other=self.make(self.data|{"branch_id":self.other_branch,"client_id":self.extra_customer,
                                  "specialist_id":self.extra_staff},"other-branch")
        self.modify("""INSERT INTO abc.memberships
            (issuer,subject,tenant_id,branch_id,role,active) VALUES (%s,%s,%s,%s,'RECEPTION',true)""",
            (fixture.ISS,"foreign-"+self.staff,self.other_tenant,self.branch))
        foreign=self.make(key="other-tenant",user="foreign-"+self.staff)
        result=self.agenda()
        self.assertEqual(result["timezone"],"Asia/Tehran")
        self.assertEqual([r["appointment_id"] for r in result["items"]],[first["appointment_id"]])
        self.assertEqual(set(result["items"][0]),{"appointment_id","service_id","start_at","end_at","state"})
        self.assertEqual([r["appointment_id"] for r in self.agenda(self.other_branch)["items"]],[other["appointment_id"]])
        self.assertEqual([r["appointment_id"] for r in self.agenda(who="foreign-"+self.staff)["items"]],
                         [foreign["appointment_id"]])
        with self.assertRaisesRegex(DomainError,"calendar_agenda_denied"):
            self.agenda(who="foreign-"+self.staff,branch=self.other_branch)

    def test_specialist_own_only_revoked_denied_and_ambiguous_branch_fails_closed(self):
        own=self.make(user=self.staff)
        self.make(self.data|{"client_id":self.extra_customer,"specialist_id":self.extra_staff},
                  "other-staff",self.extra_staff)
        self.assertEqual([r["appointment_id"] for r in self.agenda(who=self.staff)["items"]],[own["appointment_id"]])
        self.assertEqual(len(self.agenda(who=self.reception)["items"]),2)
        self.modify("UPDATE abc.memberships SET active=false WHERE subject=%s",(self.staff,))
        with self.assertRaisesRegex(DomainError,"calendar_agenda_denied"):
            self.agenda(who=self.staff)
        self.modify("""INSERT INTO abc.memberships
            (issuer,subject,tenant_id,branch_id,role,active) VALUES (%s,%s,%s,%s,'RECEPTION',true)""",
            (fixture.ISS,self.reception,self.other_tenant,self.branch))
        with self.assertRaisesRegex(DomainError,"calendar_agenda_denied"):
            self.agenda(who=self.reception)

    def seed(self,start,end):
        with psycopg.connect(self.admin) as con:
            return str(con.execute("""INSERT INTO abc_calendar.appointments
                VALUES(gen_random_uuid(),%s,%s,%s,%s,%s,'haircut',%s,%s,'Asia/Tehran','CONFIRMED',0)
                RETURNING appointment_id""",(self.tenant,self.branch,self.customer,self.staff,fixture.ISS,start,end)).fetchone()[0])

    def test_branch_local_midnight_and_dst_half_open_overlap(self):
        self.modify("UPDATE abc_calendar.branch_config SET timezone='America/New_York' WHERE tenant_id=%s AND branch_id=%s",
                    (self.tenant,self.branch))
        # 2031-03-09 advances clocks: New York's local day spans 05:00Z to 04:00Z.
        self.seed("2031-03-09T04:00Z","2031-03-09T05:00Z")
        ongoing=self.seed("2031-03-09T05:00Z","2031-03-09T05:30Z")
        crossing=self.seed("2031-03-10T03:30Z","2031-03-10T04:30Z")
        self.seed("2031-03-10T04:30Z","2031-03-10T05:00Z")
        self.assertEqual([r["appointment_id"] for r in self.agenda(day="2031-03-09")["items"]],[ongoing,crossing])
        self.assertEqual(self.agenda(day="2031-03-09")["timezone"],"America/New_York")

    def test_bounded_pagination_and_empty_day(self):
        start=datetime.fromisoformat("2031-03-20T00:00+03:30")
        ids=[self.seed(start+timedelta(minutes=30*i),start+timedelta(minutes=30*(i+1))) for i in range(42)]
        first=self.agenda()
        second=self.agenda(after=first["next"])
        self.assertEqual(len(first["items"]),40)
        self.assertIsNone(second["next"])
        self.assertEqual([r["appointment_id"] for r in first["items"]+second["items"]],ids)
        self.assertEqual(self.agenda(day="2031-03-21")["items"],[])
        for day in ("2031-02-29","2031-3-20","2031-03-20T00:00","2150-01-01"):
            with self.assertRaisesRegex(DomainError,"calendar_agenda_invalid"):
                self.agenda(day=day)
        with self.assertRaisesRegex(DomainError,"calendar_agenda_invalid"):
            self.agenda(after="nonsense")

    def test_database_read_role_has_no_branch_capacity_or_foreign_config_access(self):
        with psycopg.connect(self.calendar_dsn) as con:
            con.execute("SELECT set_config('abc.issuer',%s,true),set_config('abc.subject',%s,true)",
                        (fixture.ISS,self.reception))
            self.assertEqual({row[0] for row in con.execute("SELECT tenant_id FROM abc_calendar.branch_config")},
                             {self.tenant})
            with self.assertRaises(psycopg.errors.InsufficientPrivilege),con.transaction():
                con.execute("SELECT capacity FROM abc_calendar.branch_config")
            with self.assertRaises(psycopg.errors.InsufficientPrivilege),con.transaction():
                con.execute("UPDATE abc_calendar.branch_config SET timezone='UTC'")
        self.assertEqual(self.make()["state"],"CONFIRMED")  # writer path still works under RLS

    def test_http_strict_input_and_authorization(self):
        with self.server() as port:
            def get(path,token=None):
                con=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
                try:
                    con.request("GET",path,headers={"Authorization":token} if token else {})
                    r=con.getresponse()
                    self.assertEqual(r.getheader("Cache-Control"),"no-store")
                    return r.status,json.loads(r.read())
                finally:
                    con.close()
            query=PATH+"?"+urlencode({"branch":self.branch,"day":"2031-03-20"})
            token=self.bearer(self.reception)
            self.assertEqual(get(query)[0],401)
            self.assertEqual(get(query,token)[1]["items"],[])
            for extra in ("&branch=other","&tenant=other","&after=%FF","&day=2031-03-21"):
                self.assertEqual(get(query+extra,token)[0],400)
            self.assertEqual(get(query,self.bearer("outsider"))[0],403)
            self.assertEqual(get("/v1/appointments",token)[0],404)

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set explicit Chromium executable")
    def test_calendar_list_open_and_updates_after_move_in_browser(self):
        from playwright.sync_api import expect, sync_playwright
        a=self.make()
        self.make(self.data|{"branch_id":self.other_branch,"client_id":self.extra_customer,
                             "specialist_id":self.extra_staff},"other")
        with self.server() as port,sync_playwright() as p:
            origin=f"http://127.0.0.1:{port}"
            browser=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],
                args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu"])
            context=browser.new_context(viewport={"width":390,"height":844},
                                        extra_http_headers={"Authorization":self.bearer(self.reception)})
            page=context.new_page()
            external=[]
            page.on("request",lambda h:external.append(h.url) if not h.url.startswith(origin+"/") else None)
            page.goto(origin+"/workspace/#calendar")
            agenda=page.locator(".calendar-agenda")
            agenda.locator('[name="branch"]').fill(self.branch)
            agenda.locator('[name="day"]').fill("2031-03-20")
            agenda.get_by_role("button",name="نمایش نوبت‌ها").click()
            expect(agenda.locator("li")).to_have_count(1)
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            agenda.get_by_role("button",name="بازکردن نوبت",exact=False).click()
            expect(page.locator(".calendar-result")).to_contain_text(a["appointment_id"])
            page.set_viewport_size({"width":1440,"height":900})
            page.locator('[data-act="lang"]:visible').first.click()
            expect(agenda.get_by_role("heading",name="Branch appointments")).to_be_visible()
            move=page.locator('[data-calendar-form="move"]')
            for name,value in (("start","2031-03-20T13:00"),("end","2031-03-20T13:30"),("offset","+03:30")):
                move.locator(f'[name="{name}"]').fill(value)
            move.get_by_role("button").click()
            expect(page.locator(".calendar-status")).to_have_text("Appointment rescheduled.")
            expect(agenda.locator("li")).to_contain_text("13:00")
            agenda.locator('[name="day"]').fill("2031-03-21")
            agenda.get_by_role("button",name="Show appointments").click()
            expect(agenda.get_by_role("status")).to_contain_text("No appointments")
            self.assertFalse(external)
            context.close()
            browser.close()
