"""Browser acceptance for the existing ABC UI on the opt-in local transport."""
from contextlib import contextmanager
import json
import os
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from experiments.phase10_salon.serve_product_acceptance import PREFIX, fixture_server


@contextmanager
def running():
    with fixture_server() as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=10)


def run(browser, server, width, lang):
    with browser.new_context(viewport={"width":width,"height":844}) as context:
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(
            server.origin+"/"
        ) else route.abort())
        page = context.new_page()
        failures, external = [], []
        page.on("pageerror", lambda error: failures.append(str(error)))
        page.on("request", lambda req: external.append(req.url)
                if not req.url.startswith(server.origin+"/") else None)
        page.goto(server.origin+"/#home")
        panel = page.locator(".local-operation-panel")
        expect(panel).to_be_visible()
        if lang == "en":
            page.locator('[data-act="lang"]').click()
        expect(page.locator("html")).to_have_attribute("dir", "ltr" if lang=="en" else "rtl")

        def act(name):
            btn = page.locator(f'[data-fixture-action="{name}"]')
            expect(btn).to_be_enabled()
            with page.expect_response(lambda r: r.url.endswith(PREFIX+"/actions")) as response:
                btn.click()
            assert response.value.ok
            return response.value.json()

        def jump(target):
            page.locator(f'[data-fixture-next="{target}"]').click()
            expect(page.locator(f'[data-local-page="{target}"]')).to_be_visible()

        jump("calendar")
        booked = act("book")
        assert booked["revision"] == 1 and booked["appointment"]["receipt_sha256"]
        jump("studio")
        studio = act("studio")
        assert len(studio["studio_ids"]) == 2
        for kind in ("session", "look"):
            page.locator(f'[data-fixture-search="{kind}"]').click()
            expect(page.locator("#fixture-search-results li")).to_contain_text("fx-"+kind+"-")
        jump("stock")
        hold = act("reserve")
        assert hold["stock"] == {"on_hand":5,"reserved":4,"available":1}
        jump("calendar")
        act("complete")
        jump("stock")
        consumed = act("consume")
        assert consumed["stock"] == {"on_hand":1,"reserved":0,"available":1}
        received = act("receive")
        assert received["stock"] == {"on_hand":4,"reserved":0,"available":4}
        jump("pos")
        invoice = act("invoice")
        assert invoice["invoice"] == {"count":1,"journal_net_minor":12000}
        refunded = act("reverse")
        assert refunded["invoice"] == {"count":1,"journal_net_minor":0}
        jump("reports")
        rec = act("reconcile")
        assert rec["reconciliation"]["net_minor"] == 0
        assert rec["reconciliation"]["real_settlement"] is False
        expect(page.locator("#fixture-reconciled-net bdi")).to_have_text("0 XTS" if lang=="en" else "۰ XTS")
        jump("studio")
        done = act("withdraw")
        assert done["revision"] == 10 and done["next_action"] is None
        for kind in ("session", "look"):
            page.locator(f'[data-fixture-search="{kind}"]').click()
            expect(page.locator("#fixture-search-results li")).to_have_text(
                "No result available." if lang=="en" else "نتیجه‌ای در دسترس نیست.")
        panel.locator("summary").click()
        assert panel.evaluate("(el) => el.scrollWidth <= el.clientWidth + 2")
        page.reload()
        state = page.request.get(server.origin+PREFIX+"/state").json()
        assert state == done
        assert len({r["step"] for r in done["completed"]}) == 10
        assert not failures and not external
        return {"width":width,"lang":lang,"direction":"ltr" if lang=="en" else "rtl",
                "completed_steps":len(done["completed"]), "evidence":done["completed"],
                "inventory_counts":[hold["stock"],consumed["stock"],received["stock"]],
                "journal_net_minor":[invoice["invoice"]["journal_net_minor"],refunded["invoice"]["journal_net_minor"]],
                "reconciliation_net_minor":rec["reconciliation"]["net_minor"],
                "session_and_look_hidden_after_withdrawal":True,
                "state_preserved_on_page_reload":True, "receipt_panel_fits_viewport":True,
                "external_requests":len(external)}


if __name__ == "__main__":
    with running() as server, sync_playwright() as playwright:
        with playwright.chromium.launch(executable_path=os.getenv("ABC_CHROMIUM"),
                                        args=["--no-sandbox","--disable-dev-shm-usage"]) as browser:
            results = [run(browser, server, 390, "fa"), run(browser, server, 1440, "en")]
            print(json.dumps({"schema":"abc.phase10.product-browser-acceptance.v1","scope":"SYNTHETIC_ONLY",
                              "browser":browser.version,"runs":results,
                              "phase10_release_approved":False}, sort_keys=True, indent=2))
