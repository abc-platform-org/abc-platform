"""Check the browser trace against deterministic application receipts; not a release gate pass."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from verify_phase10_candidate import ROOT, RUNTIME, check as validate_scope

sys.path.insert(0, str(RUNTIME))
from experiments.phase10_salon.product_acceptance import FixtureProduct, STEPS  # noqa: E402


def check():
    prior = validate_scope()
    trace = json.loads((ROOT / "governance/abc_phase10_product_browser_acceptance.v1.review.json").read_text())
    if (trace["schema"] != "abc.phase10.product-browser-acceptance.v1" or
            trace["scope"] != "SYNTHETIC_ONLY" or trace["phase10_release_approved"] is not False):
        raise ValueError("Not a synthetic UI acceptance artifact")
    with TemporaryDirectory() as tmp:
        app = FixtureProduct(Path(tmp) / "ui-check.sqlite")
        slices = {step: app.act(step, i) for i, step in enumerate(STEPS)}
        final = slices[STEPS[-1]]
        expected_stocks = [slices[step]["stock"] for step in ("reserve","consume","receive")]
        expected_journal = [slices[step]["invoice"]["journal_net_minor"] for step in ("invoice","reverse")]
        expected_net = final["reconciliation"]["net_minor"]
        if (final["phase10_release_approved"] is not False or final["external_effect"] is not False or
                any(app.search(key)["results"] for key in final["studio_ids"])):
            raise ValueError("Unexpected reachability or authority after the withdrawal")
        targets = {(390, "fa", "rtl"), (1440, "en", "ltr")}
        observed = set()
        for run in trace["runs"]:
            observed.add((run["width"], run["lang"], run["direction"]))
            if (run["completed_steps"] != len(STEPS) or run["evidence"] != final["completed"] or
                    run["inventory_counts"] != expected_stocks or run["journal_net_minor"] != expected_journal or
                    run["reconciliation_net_minor"] != expected_net or run["external_requests"] != 0 or
                    run["session_and_look_hidden_after_withdrawal"] is not True or
                    run["state_preserved_on_page_reload"] is not True or
                    run["receipt_panel_fits_viewport"] is not True):
                raise ValueError("Browser trace is not consistent with recorded synthetic receipts")
        if len(trace["runs"]) != 2 or observed != targets:
            raise ValueError("Browser locale or viewport evidence is incomplete")
    return {"browser_cases":len(trace["runs"]), "journey_steps":len(STEPS), "trace_matches":True,
            "phase10":prior["phase10"], "release_authorized":False,
            "scope_coverage":prior["scope_coverage"]}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--acceptance-check", action="store_true")
    args = cli.parse_args()
    print(json.dumps(check(), sort_keys=True))
    raise SystemExit(3 if args.acceptance_check else 0)
