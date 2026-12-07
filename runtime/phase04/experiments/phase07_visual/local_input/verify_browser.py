"""Optional engineering E2E: only generated fixture files, local server, no user inputs."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class LocalOnly(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; connect-src 'none'; img-src 'none'; form-action 'none'")
        super().end_headers()

    def log_message(self, *args):
        pass


def verify(build, binary, engine):
    server=ThreadingHTTPServer(("127.0.0.1", 0), partial(LocalOnly, directory=build))
    thread=Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url=f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as playwright:
            runner=getattr(playwright,engine)
            browser=runner.launch(executable_path=binary)
            context=browser.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            page=context.new_page()
            requests,errors=[],[]
            page.on("request",lambda request:requests.append(request.url))
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.goto(url)
            picker=page.locator("#file")
            status=page.locator("#status")
            expect(picker).to_be_disabled()
            expect(status).to_have_attribute("data-result","PRIVATE_OFFLINE_REQUIRED")
            context.set_offline(True)
            expect(picker).to_be_enabled()
            before=len(requests)
            for suffix in ("png","jpg"):
                picker.set_input_files(build/"fixtures"/f"ABC-synthetic.{suffix}")
                expect(status).to_have_attribute("data-result","LOCAL_SYNTHETIC_PREVIEW")
                expect(page.locator("#view")).to_be_visible()
                expect(picker).to_have_value("")
                page.locator("#purge").tap()
                expect(status).to_have_attribute("data-result","LOCAL_PREVIEW_CLEARED")
                expect(page.locator("#view")).to_be_hidden()
            foreign=build/"fixtures"/"ABC-synthetic.png"
            modified=bytearray(foreign.read_bytes())
            modified[-1]^=1  # An unlisted digest with the same valid header.
            picker.set_input_files({"name":"unlisted.png","mimeType":"image/png","buffer":bytes(modified)})
            expect(status).to_have_attribute("data-result","NOT_APPROVED_SYNTHETIC_FIXTURE")
            expect(page.locator("#view")).to_be_hidden()
            picker.set_input_files(foreign)
            expect(page.locator("#view")).to_be_visible()
            context.set_offline(False)
            expect(status).to_have_attribute("data-result","PRIVATE_OFFLINE_REQUIRED")
            expect(page.locator("#view")).to_be_hidden()
            expect(picker).to_be_disabled()
            assert len(requests)==before and not errors, (requests, errors)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build",type=Path)
    parser.add_argument("--binary")
    parser.add_argument("--engine",choices=("chromium","webkit"),default="webkit")
    args=parser.parse_args()
    verify(args.build,args.binary,args.engine)
    print(f"PASS {args.engine}: local synthetic PNG/JPEG read, unlisted digest denied, purge and reconnect, no requests.")
