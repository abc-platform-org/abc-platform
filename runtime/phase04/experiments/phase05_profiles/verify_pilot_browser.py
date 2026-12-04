"""Exercise the generated file with Chromium offline at a narrow viewport."""
import os

from playwright.sync_api import expect, sync_playwright

from .build_pilot_preview import DEFAULT_OUTPUT


def main():
    with sync_playwright() as pw:
        with pw.chromium.launch(args=os.environ.get("ABC_STUDIO_CHROMIUM_ARGS","").split()) as browser:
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
                choose("UNKNOWN")
                status("SPECIALIST_REVIEW_REQUIRED")
                expect(page.locator("#answers button")).to_have_count(0)
                page.locator("#reset").click()
                choose("NOT_REPORTED")
                choose("RECORDED")
                choose("QUICK")
                choose("VISIBLE")
                status("REVIEW_INPUTS_COMPLETE")
                expect(page.locator("#skipped")).to_contain_text("پرسیده نشد")
                page.locator("#conflict").select_option("style_budget|FLEXIBLE")
                page.locator("#report").click()
                status("CONTRADICTION_REVIEW_REQUIRED")
                expect(page.locator("#history li")).to_have_count(5)
                expect(page.locator("#answers button")).to_have_count(0)
                page.locator("#reset").click()
                choose("NOT_REPORTED")
                choose("RECORDED")
                page.locator("#conflict").select_option("scalp_concern|REPORTED")
                page.locator("#report").click()
                status("SPECIALIST_REVIEW_REQUIRED")
                expect(page.locator("#history li")).to_have_count(3)
                expect(page.locator("#answers button")).to_have_count(0)
                page.reload()
                status("NEEDS_QUESTION")
                expect(page.locator("#history-card")).to_be_hidden()
                assert not outbound, outbound
    print("PASS: local offline mobile viewport: uncertainty, conditional skip, preference and safety conflicts, reset; no HTTP(S).")


if __name__=="__main__":
    main()
