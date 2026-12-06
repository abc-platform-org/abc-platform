"""Reproduce checkout, retry, stock movement and reversal without external effects."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .commerce import FixtureCommerce, SISTER, TEHRAN
from .scheduling import FixtureCalendar


def rehearse():
    with TemporaryDirectory() as directory:
        db = Path(directory) / "fixture.sqlite"
        commerce = FixtureCommerce(FixtureCalendar(db))
        desk, manager = "fixture:cashier", "fixture:manager"
        quantities = {"fixture:haircut": 1, "fixture:wax": 2}
        before = commerce.report(desk, TEHRAN)
        quote = commerce.quote(desk, TEHRAN, quantities)
        args = desk, TEHRAN, "fixture:post", "fixture:checkout", quantities, quote["quote_sha256"]
        sale = commerce.post_sale(*args)
        commerce = FixtureCommerce(FixtureCalendar(db))
        retry = commerce.post_sale(*args)
        after_sale = commerce.report(desk, TEHRAN)
        sister = commerce.report("fixture:north-cashier", SISTER)
        reversal = commerce.reverse_sale(manager, TEHRAN, "fixture:reverse", sale["checkout"],
                                         sale["receipt_sha256"])
        return {
            "schema": "abc.phase10.commerce-rehearsal.v1", "scope": "SYNTHETIC_ONLY",
            "before": before, "sale": sale, "repeat_matches_original": sale == retry,
            "after_sale": after_sale, "sister_branch": sister, "reversal": reversal,
            "after_reversal": commerce.report(desk, TEHRAN), "external_effect": False,
        }


if __name__ == "__main__":
    print(json.dumps(rehearse(), sort_keys=True, indent=2))
