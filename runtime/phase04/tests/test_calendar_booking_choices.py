"""Booking choices are real database projections, not held or mock inventory."""
from datetime import date
import http.client
import json
import os
import unittest

import psycopg

import test_salon_appointments_pg as fixture
import test_calendar_workspace as workspace
from abc_foundation.calendar_choices import PATH
from abc_foundation.store import DomainError

DAY=date(2031,3,20)
STAMP="2031-03-20T06:30:00.000000Z"


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class BookingChoices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.SalonAppointments.setUpClass.__func__(cls)
    setUp=fixture.SalonAppointments.setUp
    actor=fixture.SalonAppointments.actor
    make=fixture.SalonAppointments.make
    modify=fixture.SalonAppointments.modify
    counts=fixture.SalonAppointments.counts
    server=workspace.CalendarWorkspace.server
    bearer=workspace.CalendarWorkspace.bearer

    def read(self,branch=None,service=None,day=None,user=None):
        return self.app.booking_choices(self.actor(user or self.reception),branch,service,day)

    def slots(self):
        return self.read(self.branch,"haircut",DAY)["items"]

    def at(self,stamp=STAMP):
        return {v["specialist_id"] for v in self.slots() if v["start_at"]==stamp}

    def test_active_catalog_and_qualified_shift_boundaries(self):
        self.modify("INSERT INTO abc_calendar.services VALUES (%s,%s,'future',60,false)",
                    (self.tenant,self.branch))
        self.assertEqual(set(self.read()["items"]),{self.branch,self.other_branch})
        self.assertEqual(self.read(self.branch)["items"],[{"service_id":"haircut","minutes":30}])
        self.assertEqual(self.at(),{self.staff,self.extra_staff})
        self.assertFalse(self.at("2031-03-20T05:30:00.000000Z"))
        self.assertFalse(self.at("2031-03-20T15:30:00.000000Z"))
        self.modify("UPDATE abc_calendar.staff_windows SET qualified=false WHERE tenant_id=%s AND specialist_id=%s",
                    (self.tenant,self.extra_staff))
        self.assertEqual(self.at(),{self.staff})
        self.assertEqual(self.counts(),(0,0))
        with self.assertRaisesRegex(DomainError,"calendar_choices_denied"):
            self.read(self.branch,"future",DAY)
        self.assertEqual(self.read(self.branch,"haircut",date(2031,3,21))["items"],[])

    def test_busy_staff_across_branches_without_grant_and_exact_capacity(self):
        self.make(self.data|{"branch_id":self.other_branch},"sister")
        self.modify("DELETE FROM abc.memberships WHERE subject=%s AND branch_id=%s",(self.reception,self.other_branch))
        self.assertEqual(self.read()["items"],[self.branch])
        self.assertEqual(self.at(),{self.extra_staff})
        self.make(self.data|{"client_id":self.extra_customer,"specialist_id":self.extra_staff},"desk")
        self.assertEqual(self.at(),set())
        self.assertEqual(self.at("2031-03-20T07:00:00.000000Z"),{self.staff,self.extra_staff})
        self.assertEqual(self.counts(),(2,2))

    def test_capacity_checks_peak_not_total_intersects(self):
        self.modify("UPDATE abc_calendar.branch_config SET capacity=2 WHERE tenant_id=%s AND branch_id=%s",
                    (self.tenant,self.branch))
        first=self.data|{"start_at":"2031-03-20T09:45:00+03:30","end_at":"2031-03-20T10:15:00+03:30"}
        second=self.data|{"start_at":"2031-03-20T10:15:00+03:30","end_at":"2031-03-20T10:45:00+03:30"}
        self.make(first)
        self.make(second,"adjacent")
        self.assertEqual(self.at(),{self.extra_staff})
        self.modify("UPDATE abc_calendar.branch_config SET capacity=1 WHERE tenant_id=%s AND branch_id=%s",
                    (self.tenant,self.branch))
        self.assertFalse(self.at())

    def test_unauthorized_specialist_revocation_and_ambiguous_branch(self):
        self.assertEqual(self.read(user=self.staff)["items"],[])
        with self.assertRaisesRegex(DomainError,"calendar_choices_denied"):
            self.read(self.branch,"haircut",DAY,self.staff)
        self.modify("""INSERT INTO abc.memberships
             (issuer,subject,tenant_id,branch_id,role,active) VALUES (%s,%s,%s,%s,'SPECIALIST',true)""",
             (fixture.ISS,self.reception,self.other_tenant,self.branch))
        self.assertNotIn(self.branch,self.read()["items"])
        with self.assertRaisesRegex(DomainError,"calendar_choices_denied"):
            self.read(self.branch)
        self.modify("UPDATE abc.memberships SET active=false WHERE subject=%s",(self.reception,))
        self.assertEqual(self.read()["items"],[])
        with self.assertRaisesRegex(DomainError,"calendar_choices_denied"):
            self.read(self.other_branch)

    def test_runtime_cannot_read_raw_windows_or_assume_broker(self):
        with psycopg.connect(self.calendar_dsn) as con:
            for statement in ("SELECT * FROM abc_calendar.staff_windows",
                              "SET ROLE abc_calendar_availability"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege), con.transaction():
                    con.execute(statement)

    def test_http_transport_rejects_extra_filters_and_missing_identity(self):
        with self.server() as port:
            def get(query,authorized=True):
                con=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
                try:
                    con.request("GET",PATH+query,headers={"Authorization":self.bearer(self.reception)} if authorized else {})
                    r=con.getresponse();return r.status,json.loads(r.read())
                finally:
                    con.close()
            self.assertEqual(get("?",False)[0],401)
            self.assertEqual(get("")[1]["kind"],"branches")
            for query in ("?service=haircut","?branch=a&branch=b","?branch=a&tenant=b",
                          "?branch=a&service=haircut&day=2031-02-31"):
                self.assertEqual(get(query)[0],400)

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set explicit Chromium executable")
    def test_browser_dropdown_booking_race_refresh_and_agenda(self):
        from playwright.sync_api import expect,sync_playwright
        with self.server() as port,sync_playwright() as p:
            origin=f"http://127.0.0.1:{port}"
            browser=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],
               args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu"])
            ctx=browser.new_context(viewport={"width":390,"height":844},
                                    extra_http_headers={"Authorization":self.bearer(self.reception)})
            page=ctx.new_page()
            requests=[]
            page.on("request",lambda r:requests.append(r.url))
            page.goto(origin+"/workspace/#calendar")
            pick=page.locator(".calendar-picker")
            selector=lambda name:pick.locator(f'[name="{name}"]')
            selector("branch").select_option(self.branch)
            selector("service").select_option("haircut")
            selector("day").fill(DAY.isoformat())
            selector("staff").select_option(self.staff)
            selector("slot").select_option(STAMP)
            self.modify("INSERT INTO abc_calendar.client_directory VALUES (%s,%s,%s,'Case Example')",
                        (self.tenant,self.branch,self.extra_customer))
            widget=pick.locator(".customer-widget")
            widget.get_by_role("searchbox").fill("Case")
            widget.get_by_role("button",name="جست‌وجوی مشتری").click()
            widget.get_by_role("button",name="انتخاب Case Example").click()
            expect(widget.get_by_role("status")).to_contain_text("سابقهٔ نوبتی")
            self.make() # after choices were loaded, another authorized booking wins
            pick.get_by_role("button",name="تأیید و ثبت نوبت").click()
            expect(pick.locator(".calendar-picker-status")).to_contain_text("دیگر آزاد نیست")
            self.assertEqual(self.counts(),(1,1))
            selector("staff").select_option(self.staff)
            expect(selector("slot").locator(f'option[value="{STAMP}"]')).to_have_count(0)
            selector("slot").select_option("2031-03-20T07:00:00.000000Z")
            page.set_viewport_size({"width":1440,"height":900})
            page.locator('[data-act="lang"]:visible').first.click()
            pick.get_by_role("button",name="Confirm and book").click()
            expect(page.locator(".calendar-status")).to_have_text("Appointment booked.")
            expect(page.locator(".calendar-agenda li")).to_have_count(2)
            expect(widget.locator(".customer-history li")).to_have_count(1)
            self.assertEqual(self.counts(),(2,2))
            self.assertTrue(all(u.startswith(origin+"/") for u in requests))
            ctx.close();browser.close()
