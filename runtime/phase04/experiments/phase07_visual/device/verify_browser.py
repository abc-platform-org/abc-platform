"""Run the shipped file with rendering enabled and networking disabled in a mobile-sized test browser."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def verify(address, engine, browser_path):
    with sync_playwright() as playwright:
        runner = getattr(playwright, engine)
        browser = runner.launch(executable_path=browser_path)
        for viewport in ({"width": 390, "height": 844}, {"width": 320, "height": 680}):
            page = browser.new_page(viewport=viewport, is_mobile=True, has_touch=True, offline=True)
            page_errors, remote_urls = [], []
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on("request", lambda request: remote_urls.append(request.url)
                    if request.url.startswith(("http:", "https:")) else None)
            page.goto(address)
            expect(page.locator("#suite")).to_be_enabled()
            expect(page.locator("html")).to_have_attribute("dir", "rtl")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.locator("#run").tap()
            expect(page.locator("#comparison")).to_be_visible()
            warm = page.locator("#preview").get_attribute("src")
            source = page.locator("#source").get_attribute("src")
            page.locator("#variant").select_option("COOL_TEST")
            expect(page.locator("#comparison")).to_be_hidden()
            page.locator("#run").tap()
            expect(page.locator("#comparison")).to_be_visible()
            assert page.locator("#preview").get_attribute("src") != warm
            assert page.locator("#source").get_attribute("src") == source
            for fixture in ("LOW_LIGHT", "SOFT_FOCUS", "TOO_SMALL", "OVEREXPOSED"):
                page.locator("#fixture").select_option(fixture)
                page.locator("#run").tap()
                expect(page.locator("#status")).to_contain_text("نیاز به عکس مجدد")
                expect(page.locator("#comparison")).to_be_hidden()
            page.locator("#reject").tap()
            expect(page.locator("#status")).to_contain_text("خطای عمدی درست رد شد")
            expect(page.locator("#comparison")).to_be_hidden()
            page.locator("#suite").tap()
            expect(page.locator("#receipt")).not_to_have_value("")
            receipt = json.loads(page.locator("#receipt").input_value())
            assert receipt["result"] == "BROWSER_PROBE_PASS"
            assert receipt["customer_release"] is False and len(receipt["pixel_checks"]) == 5
            approved = [row for row in receipt["pixel_checks"] if row["decision"] == "REVIEW_ONLY"]
            rejected = [row for row in receipt["pixel_checks"] if row["decision"] == "REJECTED"]
            assert len(approved) == 4 and len(rejected) == 1
            assert all(row["changed_outside"] == row["changed_protected"] == 0 for row in approved)
            assert rejected[0]["changed_outside"] == rejected[0]["changed_protected"] == 1
            assert not page_errors and not remote_urls, (page_errors, remote_urls)
            page.reload()
            expect(page.locator("#receipt")).to_have_value("")
            expect(page.locator("#comparison")).to_be_hidden()
            page.close()
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--engine", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--binary")
    parser.add_argument("--data-url", action="store_true", help="Navigate to the generated address, not a file preview")
    args = parser.parse_args()
    address = args.file.read_text(encoding="ascii") if args.data_url else args.file.resolve().as_uri()
    if args.data_url and not address.startswith("data:text/html;charset=utf-8,"):
        parser.error("expected an offline ABC probe data URL")
    verify(address, args.engine, args.binary)
    print(f"PASS: offline {args.engine} touch viewports at 390 and 320 pixels")
