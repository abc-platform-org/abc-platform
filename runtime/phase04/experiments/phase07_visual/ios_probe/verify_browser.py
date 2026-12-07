"""Exercise the bundled document in WebKit. This is not a native iOS result."""
import argparse
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ASSETS = Path(__file__).resolve().parent / "App" / "ProbeAssets"


def verify(binary=None):
    document = (ASSETS / "probe.html").read_text(encoding="utf-8")
    with sync_playwright() as p:
        browser = p.webkit.launch(executable_path=binary)
        context = browser.new_context(viewport={"width": 390, "height": 844},
                                      offline=True, is_mobile=True, has_touch=True)
        for suffix in ("png", "jpg"):
            for variant in ("ASH", "COPPER"):
                check(context, document, suffix, variant)
        check(context, document, "png", "ASH", tamper=True)
        check(context, document, "png", "ASH", interrupted=True)
        browser.close()
    print("PASS WebKit: 4 preview cases, digest refusal, late-result discard, replay refusal, purge; zero requests.")


def check(context, document, suffix, variant, *, tamper=False, interrupted=False):
    page = context.new_page()
    requests, errors = [], []
    page.on("request", lambda request: requests.append(request.url))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_content(document)
    canvas = page.locator("canvas")
    expect(canvas).to_be_hidden()
    data = bytearray((ASSETS / f"ABC-synthetic.{suffix}").read_bytes())
    if tamper:
        data[-1] ^= 1
    args = [b64encode(data).decode(), "image/png" if suffix == "png" else "image/jpeg",
            sha256(data).hexdigest(), variant]
    if interrupted:
        status = page.evaluate("async args => { const job = abcRun(...args); abcClear(); return await job; }", args)
        assert status == "STALE_OR_INTERRUPTED", status
        expect(canvas).to_be_hidden()
    else:
        status = page.evaluate("args => abcRun(...args)", args)
        if tamper:
            assert status == "NOT_APPROVED_SYNTHETIC_FIXTURE", status
            expect(canvas).to_be_hidden()
        else:
            assert status == "LOCAL_SYNTHETIC_PREVIEW", status
            expect(canvas).to_be_visible()
            assert page.evaluate("document.querySelector('canvas').width") > 1
    page.evaluate("abcClear()")
    expect(canvas).to_be_hidden()
    assert page.evaluate("Array.from(document.querySelector('canvas').getContext('2d').getImageData(0,0,1,1).data)") == [0, 0, 0, 0]
    assert page.evaluate("args => abcRun(...args)", args) == "NATIVE_CONTEXT_REJECTED"
    assert not requests and not errors, (requests, errors)
    page.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary")
    verify(cli.parse_args().binary)
