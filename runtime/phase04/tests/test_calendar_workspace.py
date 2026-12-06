"""Candidate workspace: genuine browser -> verified OIDC -> disposable Postgres."""
from contextlib import contextmanager
import http.client
import os
from threading import Thread
import time
import unittest

import jwt

import test_salon_appointments_pg as fixture
from abc_foundation.http_api import create_oidc_pg_http_server
from abc_foundation.oidc import OIDCVerifier
from abc_foundation.pg_store import PostgresStore


@unittest.skipUnless(os.environ.get("ABC_TEST_PG_ADMIN_DSN"), "disposable PostgreSQL required")
class CalendarWorkspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.SalonAppointments.setUpClass.__func__(cls)

    def setUp(self):
        fixture.SalonAppointments.setUp(self)

    @contextmanager
    def server(self):
        issuer = fixture.ISS
        verifier = OIDCVerifier(issuer=issuer,audience="abc-api",jwks_uri=issuer+"/keys",
                                jwks_client=fixture.KeyStore(self.secrets.public_key()))
        with create_oidc_pg_http_server(PostgresStore(os.environ["ABC_TEST_PG_DSN"]),
                                       verifier,appointments=self.app,calendar_workspace=True) as server:
            thread = Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                yield server.server_port
            finally:
                server.shutdown()
                thread.join(timeout=5)

    def bearer(self, subject):
        now = int(time.time())
        return "Bearer "+jwt.encode({"iss":fixture.ISS,"aud":"abc-api","sub":subject,
                                      "exp":now+120,"iat":now-1,"nbf":now-1},
                                     self.secrets,algorithm="RS256",headers={"kid":"calendar-browser"})

    def test_strict_shell_and_header_boundaries(self):
        with self.server() as port:
            def get(path,headers=None):
                with_request = http.client.HTTPConnection("127.0.0.1",port,timeout=4)
                try:
                    with_request.request("GET",path,headers=headers or {})
                    r=with_request.getresponse()
                    return r.status,dict(r.getheaders()),r.read()
                finally:
                    with_request.close()
            status,headers,body=get("/workspace/")
            self.assertEqual(status,200)
            self.assertEqual(headers["Cache-Control"],"no-store")
            self.assertEqual(headers["X-Frame-Options"],"DENY")
            self.assertIn(b"connect-src 'self'",body)
            self.assertIn(b"calendar-product.js",body)
            self.assertEqual(get("/workspace/studio.js?rev=phase10rc1")[0],200)
            self.assertEqual(get("/workspace/%2e%2e/server_oidc.py")[0],404)
            self.assertEqual(get("/workspace/",{"Host":"wrong.example.test"})[0],403)
            self.assertEqual(get("/workspace/",{"Origin":"https://wrong.example.test"})[0],403)
            self.assertEqual(get("/workspace/",{"Sec-Fetch-Site":"cross-site"})[0],403)
            self.assertEqual(get("/v1/appointments/00000000-0000-0000-0000-000000000000")[0],401)
            self.assertNotIn("Access-Control-Allow-Origin",headers)
            self.assertNotIn("Set-Cookie",headers)

    def test_opt_in_requires_appointment_adapter(self):
        with self.assertRaisesRegex(ValueError,"requires the IPv4 loopback"):
            create_oidc_pg_http_server(None,object(),calendar_workspace=True)

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set explicit Chromium executable")
    def test_live_booking_lost_response_conflict_lookup_reschedule_and_access(self):
        from playwright.sync_api import expect, sync_playwright
        with self.server() as port, sync_playwright() as p:
            origin=f"http://127.0.0.1:{port}"
            browser=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],
                                      args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu"])
            desk=self.bearer(self.reception)
            context=browser.new_context(viewport={"width":390,"height":844},
                                        extra_http_headers={"Authorization":desk})
            page=context.new_page()
            page.set_default_timeout(6000)
            unexpected=[]
            errors=[]
            page.on("request",lambda h:unexpected.append(h.url) if not h.url.startswith(origin+"/") else None)
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(origin+"/workspace/#calendar")
            expect(page.locator("html")).to_have_attribute("dir","rtl")
            self.assertTrue(page.evaluate("Boolean(window.ABC_CALENDAR_PRODUCT)"),errors)
            expect(page.get_by_role("heading",name="تقویم سالن")).to_be_visible()
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            def form(kind):
                return page.locator(f'[data-calendar-form="{kind}"]')
            def fill(kind,fields):
                for name,value in fields.items():
                    form(kind).locator(f'[name="{name}"]').fill(value)
            def send(kind):
                form(kind).get_by_role("button").click()
            def status(line):
                expect(page.locator(".calendar-status")).to_have_text(line)
            base={k:self.data[k] for k in ("branch_id","service_id","specialist_id","client_id")}
            window={"start":"2031-03-20T10:00","end":"2031-03-20T10:30","offset":"+03:30"}
            keys=[]
            def lost(route):
                if route.request.method=="POST":
                    keys.append(route.request.headers["idempotency-key"])
                    if len(keys)==1:
                        self.assertEqual(route.fetch().status,200)
                        route.abort()
                        return
                route.continue_()
            page.route(origin+"/v1/appointments",lost)
            if not page.locator(".calendar-manual").evaluate("x=>x.open"):
                page.locator(".calendar-manual summary").click()
            fill("create",base|window)
            send("create")
            status("نتیجه هنوز معلوم نیست. برای جلوگیری از ثبت دوباره، فقط همین درخواست را تکرار کنید.")
            expect(form("create").get_by_role("button")).to_be_disabled()
            page.get_by_role("button",name="تلاش دوباره با همان درخواست").click()
            status("نوبت ثبت شد.")
            self.assertEqual(len(keys),2)
            self.assertEqual(keys[0],keys[1])
            self.assertEqual(fixture.SalonAppointments.counts(self),(1,1))
            ref=form("lookup").locator('[name="appointment"]').input_value()
            expect(page.locator(".calendar-result")).to_contain_text(ref)
            if not page.locator(".calendar-manual").evaluate("x=>x.open"):
                page.locator(".calendar-manual summary").click()
            fill("create",base|window)
            send("create")
            status("این زمان با نوبت دیگری تداخل دارد. زمان دیگری انتخاب کنید.")
            page.reload()
            page.set_viewport_size({"width":1440,"height":900})
            page.locator('[data-act="lang"]:visible').first.click()
            expect(page.locator("html")).to_have_attribute("dir","ltr")
            expect(page.get_by_role("heading",name="Salon calendar")).to_be_visible()
            fill("lookup",{"appointment":ref})
            send("lookup")
            status("Appointment retrieved.")
            # Independently move it before this tab submits with its old version.
            self.app.reschedule(fixture.SalonAppointments.actor(self,self.reception),ref,fixture.LATER,"other-tab",0)
            new={"start":"2031-03-20T13:00","end":"2031-03-20T13:30","offset":"+03:30"}
            fill("move",new)
            send("move")
            status("The appointment has changed. Look it up again before rescheduling.")
            expect(form("move")).to_have_count(0)
            send("lookup")
            status("Appointment retrieved.")
            fill("move",new)
            send("move")
            status("Appointment rescheduled.")
            expect(page.locator(".calendar-result")).to_contain_text("13:00")
            self.assertEqual(fixture.SalonAppointments.counts(self),(1,3))
            self.assertEqual(self.app.get(fixture.SalonAppointments.actor(self),ref)["record_version"],2)
            self.assertFalse(unexpected)
            self.assertFalse(errors)
            context.close()
            other=browser.new_context(extra_http_headers={"Authorization":self.bearer("not-a-member")})
            restricted=other.new_page()
            restricted.goto(origin+"/workspace/#calendar")
            restricted.locator('[name="appointment"]').fill(ref)
            restricted.locator('[data-calendar-form="lookup"] button').click()
            expect(restricted.locator(".calendar-status")).to_contain_text("نوبت پیدا نشد")
            expect(restricted.locator(".calendar-result")).to_be_empty()
            other.close()
            browser.close()
