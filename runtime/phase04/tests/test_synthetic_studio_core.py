"""Local Phase 07 calibration from scoped original to two validated previews."""
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from PIL import Image, ImageChops

from abc_foundation.store import DomainError
from abc_foundation.synthetic_capture_quality import _sample
from abc_foundation.synthetic_preview_visual import SIZE, calibration_masks, render_calibration
import test_synthetic_private_preview as preview


class StudioPixelControls(unittest.TestCase):
    def test_fixed_region_two_distinct_variants_no_pixel_leak(self):
        editable,protected=calibration_masks()
        self.assertIsNone(ImageChops.multiply(editable,protected).getbbox())
        for fixture in ("REFERENCE","REFERENCE_ALT"):
            with self.subTest(fixture=fixture):
                source=_sample(fixture).convert("RGB")
                warm=render_calibration(source.tobytes(),"WARM_TEST")
                cool=render_calibration(source.tobytes(),"COOL_TEST")
                self.assertNotEqual(warm.preview_digest,cool.preview_digest)
                self.assertEqual(warm.source_digest,cool.source_digest)
                self.assertEqual(warm.editable_digest,cool.editable_digest)
                self.assertEqual(warm.protected_digest,cool.protected_digest)
                for result in (warm,cool):
                    output=Image.frombytes("RGB",SIZE,result.pixels)
                    diff=ImageChops.difference(source,output)
                    empty=Image.new("RGB",SIZE)
                    self.assertIsNone(Image.composite(diff,empty,ImageChops.invert(editable)).getbbox())
                    self.assertIsNone(Image.composite(diff,empty,protected).getbbox())
                    self.assertGreater(result.changed_inside,0)

    def test_independent_qa_rejects_deliberate_mask_violation(self):
        pixels=_sample("REFERENCE").convert("RGB").tobytes()
        with patch("abc_foundation.synthetic_preview_visual.inward_alpha",return_value=Image.new("L",SIZE,255)):
            with self.assertRaisesRegex(ValueError,"pixel guard failed"):
                render_calibration(pixels,"COOL_TEST")
        with self.assertRaisesRegex(ValueError,"variant unavailable"):
            render_calibration(pixels,"EXTERNAL_GENERATOR")


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class StudioCoreJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        preview.SyntheticPrivatePreview.setUpClass.__func__(cls)

    setUp=preview.SyntheticPrivatePreview.setUp
    actor=preview.SyntheticPrivatePreview.actor
    make=preview.SyntheticPrivatePreview.make
    modify=preview.SyntheticPrivatePreview.modify
    bearer=preview.SyntheticPrivatePreview.bearer
    consult=preview.SyntheticPrivatePreview.consult
    booked=preview.SyntheticPrivatePreview.booked
    cmd=preview.SyntheticPrivatePreview.cmd
    store=staticmethod(preview.SyntheticPrivatePreview.store)
    http=preview.SyntheticPrivatePreview.http
    call=preview.SyntheticPrivatePreview.call
    register=preview.SyntheticPrivatePreview.register
    grant_purpose=preview.SyntheticPrivatePreview.grant_purpose
    grant_both=preview.SyntheticPrivatePreview.grant_both
    raw_rows=preview.SyntheticPrivatePreview.raw_rows
    storage=preview.SyntheticPrivatePreview.storage
    withdraw_storage=preview.SyntheticPrivatePreview.withdraw_storage
    run_action=preview.SyntheticPrivatePreview.run_action
    stored=preview.SyntheticPrivatePreview.stored
    server=preview.SyntheticPrivatePreview.server

    def test_private_variant_receipts_and_fail_closed_fallback(self):
        self.grant_both(); storage=self.storage(); source=self.register()
        old_original=self.raw_rows()
        key=str(uuid4())
        def prepare(variant,key):
            return self.run_action("prepare",asset_id=source["asset_id"],request_id=key,variant=variant)
        with self.assertRaisesRegex(DomainError,"fixture_studio_variant_unavailable"):
            prepare("EXTERNAL_GENERATOR",str(uuid4()))
        self.assertEqual(self.stored(),0)
        warm=prepare("WARM_TEST",key)
        with self.assertRaisesRegex(DomainError,"fixture_preview_stale"):
            prepare("COOL_TEST",key)
        cool=prepare("COOL_TEST",str(uuid4()))
        out=[self.run_action("render",job_id=job["job_id"]) for job in (warm,cool)]
        self.assertEqual(self.stored(),2)
        self.assertEqual(self.raw_rows(),old_original)
        self.assertNotEqual(out[0]["preview_digest"],out[1]["preview_digest"])
        self.assertEqual(out[0]["source_digest"],out[1]["source_digest"])
        self.assertEqual(out[0]["visual_evidence"],out[1]["visual_evidence"])
        for item in out:
            shown=self.run_action("view",variant=item["variant"])
            self.assertEqual(shown["preview_id"],item["preview_id"])
            self.assertFalse(shown["execution_authorized"])
        self.withdraw_storage(storage)
        for variant in ("WARM_TEST","COOL_TEST"):
            with self.assertRaisesRegex(DomainError,"fixture_preview_storage_required"):
                self.run_action("view",variant=variant)

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set Chromium")
    def test_specialist_switches_between_two_private_verified_variants(self):
        from playwright.sync_api import expect, sync_playwright
        self.grant_both();self.storage();self.register()
        with self.server() as port,sync_playwright() as p:
            url=f"http://127.0.0.1:{port}"
            browser=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],args=["--no-sandbox"])
            ctx=browser.new_context(viewport={"width":390,"height":844},
                extra_http_headers={"Authorization":self.bearer(self.staff)})
            page=ctx.new_page(); errors=[]; external=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:external.append(r.url) if not r.url.startswith(url+"/") else None)
            page.goto(url+"/workspace/consent-lab.html")
            page.locator("#session").fill(self.sid);page.locator("#open button").click()
            page.locator('#original-custody [data-action="read"]').click()
            panel=page.locator("#private-preview")
            build=panel.get_by_role("button",name="ساخت پیش‌نمایش")
            image=panel.locator("img")
            build.click();expect(image).to_be_visible()
            first=image.get_attribute("src")
            expect(panel).to_contain_text("قسمت حفاظت‌شده تغییر نکرد")
            panel.locator("select").select_option("COOL_TEST")
            expect(image).to_be_hidden()
            build.click();expect(image).to_be_visible()
            self.assertNotEqual(image.get_attribute("src"),first)
            panel.locator("select").select_option("WARM_TEST")
            panel.get_by_role("button",name="نمایش پیش‌نمایش ثبت‌شده").click()
            expect(image).to_be_visible()
            self.assertEqual(image.get_attribute("src"),first)
            self.assertEqual(self.stored(),2)
            self.assertEqual(errors+external,[])
            ctx.close();browser.close()
