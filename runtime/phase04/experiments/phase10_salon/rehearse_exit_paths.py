"""Reproduce three remaining Phase 10 paths locally without granting release."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import commerce as c, scheduling as s
from .material_reservations import FixtureMaterials
from .settlement import FixtureSettlement, FixtureSettlementLine
from .studio_search import FixtureStudioSearch
from .visits import FixtureVisits


def rehearse():
    with TemporaryDirectory() as directory:
        db = Path(directory) / "fixture.sqlite"
        calendar = s.FixtureCalendar(db)
        stock, studio, visits = FixtureMaterials(calendar), FixtureStudioSearch(calendar), FixtureVisits(calendar)
        manager, specialist, desk, cashier = "fixture:manager", "fixture:s1", "fixture:desk", "fixture:cashier"
        branch, sku, service = s.TEHRAN, "fixture:wax", "fixture:haircut"
        appointment = calendar.book(desk, branch, "fixture:book", s.Slot("fixture:c1", specialist, service, 540))
        visit, source = appointment["appointment_id"], appointment["receipt_sha256"]
        studio_pair = studio.start(specialist, branch, visit, source, fixture_consent=True)["results"]
        matched = [studio.search(manager, branch, item["id"])["results"][0] for item in studio_pair]
        foreign = [studio.search("fixture:other-manager", s.OTHER, item["id"])["results"] for item in studio_pair]
        studio.withdraw_visual(specialist, branch, visit)
        withdrawn = [studio.search(manager, branch, item["id"])["results"] for item in studio_pair]
        hold = stock.reserve(manager, branch, "fixture:hold", visit, sku, 4, source)
        before = stock.availability(manager, branch)
        completion = visits.complete(specialist, branch, "fixture:complete", visit, source, minute=570)
        movement = stock.consume(manager, branch, "fixture:consume", visit, sku, 4, hold["receipt_sha256"],
                                 completion["receipt_sha256"])
        after = stock.availability(manager, branch)
        supply = stock.receive(manager, branch, "fixture:receive", sku, 3, "fixture:replacement")
        replenished = stock.availability(manager, branch)
        quote = visits.quote(cashier, branch, {service: 1})
        sale = visits.invoice(cashier, branch, "fixture:invoice", visit, completion["receipt_sha256"],
                              {service: 1}, quote["quote_sha256"])["invoice"]
        reversal = visits.reverse(manager, branch, "fixture:reverse", sale["receipt_sha256"])
        settlement = FixtureSettlement(s.FixtureCalendar(db))
        statements = (
            FixtureSettlementLine("fixture:statement-sale", sale["receipt_sha256"], sale["amount_minor"],
                                  c.UNIT, 570, "SETTLED"),
            FixtureSettlementLine("fixture:statement-reversal", reversal["receipt_sha256"],
                                  reversal["amount_minor"], c.UNIT, 600, "SETTLED"),
        )
        return {"definition": "abc.phase10.exit-paths-rehearsal.v1", "scope": "SYNTHETIC_ONLY",
                "studio_search": {"matched": matched, "after_withdrawal": withdrawn, "other_tenant": foreign},
                "materials": {"reserved": before, "consumed": after, "replenished": replenished,
                              "consumption_receipt": movement["stock_movement"]["receipt_sha256"],
                              "receipt_of_fixture_lot": supply["receipt_sha256"]},
                "settlement": {"sale_window": settlement.reconcile(manager, branch, statements, 540, 600),
                               "reconciled": settlement.reconcile(manager, branch, statements, 540, 601),
                               "missing_line": settlement.reconcile(manager, branch, statements[:1], 540, 601)},
                "external_effect": False, "phase10_release_approved": False}


if __name__ == "__main__":
    print(json.dumps(rehearse(), indent=2, sort_keys=True))
