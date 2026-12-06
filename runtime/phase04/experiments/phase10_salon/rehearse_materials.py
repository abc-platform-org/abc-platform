"""Synthetic proof that an active reservation changes availability, not stock."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from . import scheduling as s
from .commerce import FixtureCommerce
from .material_reservations import FixtureMaterials


def rehearse():
    with TemporaryDirectory() as directory:
        cal = s.FixtureCalendar(Path(directory) / "materials.sqlite")
        stock, sales = FixtureMaterials(cal), FixtureCommerce(cal)
        manager, desk, cashier = "fixture:manager", "fixture:desk", "fixture:cashier"
        branch, sku = s.TEHRAN, "fixture:wax"
        visit = cal.book(desk, branch, "fixture:book",
                         s.Slot("fixture:c1", "fixture:s1", "fixture:haircut", 540))
        args = (manager, branch, "fixture:hold", visit["appointment_id"], sku, 4, visit["receipt_sha256"])
        initial = stock.availability(manager, branch)
        hold = stock.reserve(*args)
        held = stock.availability(manager, branch)
        q = sales.quote(cashier, branch, {sku: 2})
        try:
            sales.post_sale(cashier, branch, "fixture:sale", "fixture:cart", {sku: 2}, q["quote_sha256"])
        except s.Denied as exc:
            if str(exc) != "COMMERCE_STOCK_HELD_FOR_VISIT":
                raise
            refused = str(exc)
        else:
            raise RuntimeError("competing checkout unexpectedly consumed reserved materials")
        release = stock.release(manager, branch, "fixture:release", visit["appointment_id"],
                                sku, 4, hold["receipt_sha256"])
        final = stock.availability(manager, branch)
        return {
            "schema": "abc.phase10.material-reservation-rehearsal.v1", "scope": "SYNTHETIC_ONLY",
            "initial": initial, "hold": hold, "held": held, "release": release, "released": final,
            "competing_sale": refused, "external_effect": False,
        }


if __name__ == "__main__":
    print(json.dumps(rehearse(), sort_keys=True, indent=2))
