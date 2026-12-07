"""Actual built-in pixels, canonical scope, and the synthetic retake journey."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator, FormatChecker

from abc_foundation import synthetic_capture_quality as quality
import test_canonical_consent_preview as canonical
import test_synthetic_consent_lab as lab

PATH="/_calendar/v1/synthetic-capture-quality"
VALIDATOR=Draft202012Validator(json.loads((Path(__file__).resolve().parents[3]/
    "contracts/review/abc_synthetic_capture_quality.v1.schema.json").read_text()),format_checker=FormatChecker())


class BuiltInQuality(unittest.TestCase):
    def test_every_measurement_is_deterministic_and_distinct(self):
        cases={"REFERENCE":[],"REFERENCE_ALT":[],"LOW_LIGHT":["UNDEREXPOSED"],"SOFT_FOCUS":["INSUFFICIENT_DETAIL"],
               "TOO_SMALL":["INSUFFICIENT_RESOLUTION"],"OVEREXPOSED":["OVEREXPOSED"]}
        hashes=set()
        for fixture,reasons in cases.items():
            with self.subTest(fixture=fixture):
                report=quality._measure(fixture)
                self.assertEqual(report,quality._measure(fixture))
                self.assertEqual(report["issues"],reasons)
                self.assertEqual(report["status"],"RETAKE_REQUIRED" if reasons else "READY_FOR_SYNTHETIC_REVIEW")
                self.assertFalse(report["stored"])
                hashes.add(report["source_pixel_digest"])
        self.assertEqual(len(hashes),len(cases))
        with self.assertRaises(ValueError):
            quality._measure("local-file")


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class CaptureQualityIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        canonical.CanonicalConsentPreview.setUpClass.__func__(cls)

    setUp=canonical.CanonicalConsentPreview.setUp
    actor=canonical.CanonicalConsentPreview.actor
    make=canonical.CanonicalConsentPreview.make
    modify=canonical.CanonicalConsentPreview.modify
    bearer=canonical.CanonicalConsentPreview.bearer
    consult=canonical.CanonicalConsentPreview.consult
    booked=canonical.CanonicalConsentPreview.booked
    cmd=canonical.CanonicalConsentPreview.cmd
    store=staticmethod(canonical.CanonicalConsentPreview.store)
    server=canonical.CanonicalConsentPreview.server
    http=canonical.CanonicalConsentPreview.http
    choice=canonical.CanonicalConsentPreview.choice
    approve=canonical.CanonicalConsentPreview.approve
    no_media=canonical.CanonicalConsentPreview.no_media

    def body(self,fixture="REFERENCE",sid=None):
        return {"session_id":sid or self.sid,"fixture":fixture}

    def allow(self):
        refs={}
        for kind in ("CAPTURE","AI_PROCESSING"):
            refs[kind]=self.choice(kind)
            self.approve(kind,refs[kind])
        return refs

    def test_input_shape_scope_and_disable_default(self):
        with self.server(False) as port:
            self.assertEqual(self.http(port,PATH,self.body(),self.staff)[0],404)
            self.assertEqual(self.http(port,"/workspace/capture-quality.js")[0],404)
        with self.server() as port:
            self.assertEqual(self.http(port,PATH,self.body())[0],401)
            self.assertEqual(self.http(port,PATH,self.body("https://untrusted.invalid/a"),self.staff)[0],400)
            self.assertEqual(self.http(port,PATH,self.body()|{"image":"unexpected"},self.staff)[0],400)
            self.assertEqual(self.http(port,PATH,self.body(),self.staff)[0],403)
            cap=self.choice("CAPTURE")
            self.approve("CAPTURE",cap)
            self.assertEqual(self.http(port,PATH,self.body(),self.staff)[0],403)
            ai=self.choice("AI_PROCESSING")
            self.approve("AI_PROCESSING",ai)
            for who in (self.reviewer,self.client,self.extra_staff,self.reception):
                self.assertEqual(self.http(port,PATH,self.body(),who)[0],403)
            self.assertEqual(self.http(port,PATH,self.body(sid=self.second),self.staff)[0],403)
            for fixture in quality.FIXTURES:
                code,data=self.http(port,PATH,self.body(fixture),self.staff)
                self.assertEqual(code,200)
                report=json.loads(data)
                VALIDATOR.validate(report)
                self.assertEqual((report["session_id"],report["state_version"],report["fixture"]),(self.sid,0,fixture))
            self.assertEqual(self.http(port,"/v1/consultations/"+self.sid+"/media",{},self.staff)[0],501)
        self.no_media()

    def test_revocation_during_quality_disconnects_report(self):
        refs=self.allow()
        measure=quality._measure
        calls=[]
        def revoke_before_release(fixture):
            answer=measure(fixture)
            calls.append(answer["status"])
            self.cmd("withdraw",self.client,purpose="AI_PROCESSING",ref=refs["AI_PROCESSING"])
            return answer

        with self.server() as port, patch.object(quality,"_measure",side_effect=revoke_before_release):
            code,result=self.http(port,PATH,self.body(),self.staff)
            self.assertEqual(code,403)
            self.assertNotIn("source_pixel_digest",json.loads(result))
            code,_=self.http(port,PATH,self.body(),self.staff)
            self.assertEqual(code,403)
        self.assertEqual(calls,["READY_FOR_SYNTHETIC_REVIEW"])  # second request never measured
        self.no_media()

    def test_unmarked_legacy_consent_is_not_a_fixture_enrollment(self):
        self.modify("""INSERT INTO abc.consent_evidence (consent_id,tenant_id,branch_id,session_id,client_id,
          status,purpose,evidence_digest,disclosure_version,retention_policy_id)
          VALUES(gen_random_uuid(),%s,%s,%s,%s,'PENDING_VERIFICATION',ARRAY['CAPTURE','AI_PROCESSING'],
          'legacy-only-witness','v1','test-only')""",(self.tenant,self.branch,self.sid,self.customer))
        self.modify("""UPDATE abc.consent_evidence SET status='ACTIVE',verified_at=now(),valid_until=now()+interval '10 minutes'
          WHERE session_id=%s""",(self.sid,))
        self.assertTrue(self.store().authorize_capture_preflight(self.actor(self.staff),self.sid,0)["consent_checked"])
        with self.server() as port:
            self.assertEqual(self.http(port,PATH,self.body(),self.staff)[0],403)
        self.no_media()

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set Chromium")
    def test_browser_retake_replaces_only_synthetic_input_and_revocation_denies(self):
        from playwright.sync_api import expect,sync_playwright
        refs=self.allow()
        with self.server() as port,sync_playwright() as p:
            url=f"http://127.0.0.1:{port}"
            b=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],args=["--no-sandbox"])
            ctx=b.new_context(viewport={"width":390,"height":844},extra_http_headers={"Authorization":self.bearer(self.staff)})
            errors=[]
            page=ctx.new_page()
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:errors.append(r.url) if not r.url.startswith(url+"/") else None)
            panel=page.locator("#capture-quality")
            page.goto(url+"/workspace/consent-lab.html")
            page.locator("#session").fill(self.sid)
            page.locator("#open button").click()
            expect(panel).to_be_visible()
            expect(page.locator("html")).to_have_attribute("dir","rtl")
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            self.assertEqual(page.locator('input[type=file],video').count(),0)
            select=panel.locator("#fixture-choice")
            button=panel.get_by_role("button")
            select.select_option("SOFT_FOCUS")
            button.click()
            expect(panel.get_by_role("status")).to_contain_text("نمونهٔ جایگزین")
            expect(panel.locator("ul")).to_contain_text("نمونه تار است")
            select.select_option("REFERENCE")
            button.click()
            expect(panel.get_by_role("status")).to_contain_text("قابل بررسی است")
            self.cmd("withdraw",self.client,ref=refs["CAPTURE"])
            button.click()
            expect(panel.get_by_role("status")).to_contain_text("بررسی ممکن نیست")
            expect(panel.locator("details")).to_be_hidden()
            self.assertEqual(errors,[])
            self.no_media()
            ctx.close()
            b.close()
