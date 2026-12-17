"""Exercise the generated file with Chromium offline at a narrow viewport."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from .build_pilot_preview import DEFAULT_OUTPUT
from .review_packet import read_packet, verify_packet


def main():
    with sync_playwright() as pw:
        executable = os.environ.get("ABC_CALENDAR_BROWSER")
        if executable and (not Path(executable).is_absolute() or not Path(executable).is_file()
                           or not os.access(executable, os.X_OK)):
            raise ValueError("invalid explicit Chromium executable")
        with pw.chromium.launch(executable_path=executable, args=os.environ.get("ABC_STUDIO_CHROMIUM_ARGS","").split()) as browser:
            with browser.new_context(offline=True,viewport={"width":390,"height":844}) as context:
                page=context.new_page()
                outbound=[]
                page.on("request", lambda request:outbound.append(request.url) if request.url.startswith(("http:","https:")) else None)
                page.goto(DEFAULT_OUTPUT.resolve().as_uri())
                state=page.locator("#state")
                def choose(value):
                    page.locator(f"#answers [data-value={value}]").click()
                def status(value):
                    expect(state).to_have_attribute("data-status",value)
                status("NEEDS_QUESTION")
                expect(page.locator("bdi#version")).to_have_attribute("dir","ltr")
                expect(page.locator("bdi#version")).to_have_text("2026-12-04.a1")
                for width in [320,390,844,1440]:
                    page.set_viewport_size({"width":width,"height":844})
                    assert page.evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth")
                    assert page.locator("#answers button").first.bounding_box()["height"] >= 44
                page.set_viewport_size({"width":390,"height":844})
                page.locator("#answers [data-value=UNKNOWN]").focus()
                page.keyboard.press("Enter")
                expect(state).to_be_focused()
                status("SPECIALIST_REVIEW_REQUIRED")
                expect(page.locator("#download-receipt")).to_be_hidden()
                expect(page.locator("#answers button")).to_have_count(0)
                expect(page.locator("#stop-reasons")).to_contain_text("نگرانی اعلام‌شده")
                page.locator("#reset").click()
                choose("NOT_REPORTED")
                expect(page.locator("#response-source")).to_contain_text("نه تأیید متخصص واقعی")
                choose("RECORDED")
                choose("QUICK")
                choose("VISIBLE")
                status("REVIEW_INPUTS_COMPLETE")
                with page.expect_download() as receipt:
                    page.locator("#download-receipt").click()
                assert receipt.value.suggested_filename=="abc-haircut-synthetic-review.json"
                result=verify_packet(read_packet(receipt.value.path()))
                assert not result["human_review_attested"] and not result["production_release_allowed"]
                expect(page.locator("#skipped")).to_contain_text("پرسیده نشد")
                expect(page.locator("#explanation")).to_contain_text("این پیام به معنی مناسب‌بودن خدمت")
                expect(page.locator("#history")).to_contain_text("گفتهٔ مراجعه‌کنندهٔ فرضی")
                expect(page.locator("#history")).to_contain_text("مشاهدهٔ فرضی ارزیاب")
                page.locator("#conflict-box summary").click()
                page.locator("#conflict").select_option("style_budget|FLEXIBLE")
                page.locator("#report").click()
                status("CONTRADICTION_REVIEW_REQUIRED")
                expect(page.locator("#download-receipt")).to_be_hidden()
                expect(page.locator("#history li")).to_have_count(5)
                expect(page.locator("#stop-reasons")).to_contain_text("زمان رسیدگی روزانه")
                expect(page.locator("#answers button")).to_have_count(0)
                page.locator("#reset").click()
                choose("NOT_REPORTED")
                choose("RECORDED")
                page.locator("#conflict-box summary").click()
                page.locator("#conflict").select_option("scalp_concern|REPORTED")
                page.locator("#report").click()
                status("SPECIALIST_REVIEW_REQUIRED")
                expect(page.locator("#history li")).to_have_count(3)
                expect(page.locator("#answers button")).to_have_count(0)
                page.reload()
                status("NEEDS_QUESTION")
                expect(page.locator("#history-empty")).to_be_visible()
                expect(page.locator("#history li")).to_have_count(0)
                assert not outbound, outbound
            with browser.new_context(offline=True,java_script_enabled=False) as fallback:
                plain=fallback.new_page()
                plain.goto(DEFAULT_OUTPUT.resolve().as_uri())
                expect(plain.locator("#state")).to_have_text("مشاوره بارگذاری نشده است")
                expect(plain.locator("#explanation")).to_contain_text("پیش‌نمایش فایل")
                expect(plain.locator("#download-receipt")).to_be_hidden()
    print("PASS: #131 offline Chromium: 320/390/844/1440 widths, touch targets, keyboard/focus, uncertainty/conflicts, receipt verification, reset, no-script fallback; no HTTP(S).")


if __name__=="__main__":
    main()
