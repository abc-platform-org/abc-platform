"""One typed internal read/recommendation path. There is no execution here."""
from .engagement import FixtureEngagement
from .insight import booking_insight


def business_pulse(calendar, manager, desk, branch, start_minute, end_minute):
    """Expose distinct source boundaries and refuse to invent period revenue."""
    notices = FixtureEngagement(calendar).inbox(manager, branch)
    appointments = booking_insight(calendar, desk, branch, start_minute, end_minute)
    return {
        "definition": "abc.phase10.business-pulse.v1", "scope": "SYNTHETIC_ONLY",
        "branch": list(branch), "mode": "READ", "notices": notices["items"],
        "appointment_window": appointments, "period_revenue": {
            "status": "UNAVAILABLE_NO_SETTLEMENT_TIMESTAMPS", "amount": None, "currency": None,
        },
        "fixture_journal_net": {
            "scope": "ALL_COMMITTED_FIXTURE_RECEIPTS_NOT_PERIOD_SETTLEMENT",
            "amount_minor": notices["sales_net_minor"], "unit": notices["unit"],
            "as_of_sequence": notices["sale_as_of_sequence"],
            "source_sha256": notices["sales_source_receipt_sha256"],
        },
        "snapshot_policy": "separate provenance: appointment window and committed commerce sequence",
        "external_delivery": False,
    }


def recommend_stock(calendar, manager, branch):
    items = FixtureEngagement(calendar).inbox(manager, branch)["items"]
    return {"mode": "RECOMMEND", "scope": "SYNTHETIC_ONLY", "branch": list(branch),
            "review_only": True, "execution": "NOT_AVAILABLE_IN_THIS_ROUTE",
            "suggestions": [{"kind": "REVIEW_LOW_STOCK", "sku": i["sku"], "source_id": i["id"],
                             "stock_receipt_sha256": i["stock_receipt_sha256"]}
                            for i in items if i["kind"] == "REORDER"]}
