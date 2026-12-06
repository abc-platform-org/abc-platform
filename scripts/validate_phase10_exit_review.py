"""Verify the evidence ledger; never infer acceptance from synthetic test results."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = "docs/01-product/phase-01/SALON_OS_REQUIREMENTS.md"


def validate(root, packet):
    source = (root / REQUIREMENTS).read_text(encoding="utf-8")
    expected = set(re.findall(r"^\| (ABC-F\d{2}) \|", source, flags=re.MULTILINE))
    rows = packet["acceptance_rows"]
    ids = [row["id"] for row in rows]
    if len(ids) != 18 or set(ids) != expected:
        raise ValueError("Phase 10 launch requirement coverage must match 18 unique canonical IDs.")
    if (packet["schema"] != "abc.phase10.exit-review.v1" or packet["scope"] != "SYNTHETIC_ONLY"
            or packet["phase_10"] != "HOLD" or packet["release_authorized"] is not False):
        raise ValueError("This synthetic review is not authority to close or release Phase 10.")
    for row in rows:
        if row["acceptance"] != "OPEN" or not row["gap"].strip():
            raise ValueError("Each canonical requirement must retain its unmet acceptance condition.")
        ref = row["engineered_evidence"]
        if row["engineering"] == "LOCAL_SLICE_ONLY":
            if not ref.startswith("runtime/phase04/experiments/phase10_salon/") or not (root / ref).is_file():
                raise ValueError("Missing or invalid local evidence reference.")
        elif row["engineering"] != "RELATED_DRAFT" or not re.fullmatch(r"PR #\d+( / #\d+)*", ref):
            raise ValueError("Unclassified evidence.")
    packages = [row["id"] for row in packet["work_packages"]]
    if set(packages) != {f"ABC-L10-0{i}" for i in range(1, 4)} or len(packages) != 3:
        raise ValueError("Invalid Phase 10 work package coverage.")
    expected_blockers = {"integration", "phase04_dependency", "independent_review", "issue63", "issue79"}
    if set(packet["blockers"]) != expected_blockers or any(
            not value.startswith("OPEN_") for value in packet["blockers"].values()):
        raise ValueError("Unresolved blockers cannot be erased or marked complete here.")
    artifact = json.loads((root / packet["synthetic_artifact"]).read_text(encoding="utf-8"))
    if artifact["scope"] != "SYNTHETIC_ONLY" or artifact["external_effect"] is not False:
        raise ValueError("Unexpected synthetic artifact scope.")
    return {"tracked": len(rows), "accepted": 0, "phase_10": "HOLD", "external_effect": False}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--acceptance-check", action="store_true")
    args = cli.parse_args()
    packet = json.loads((ROOT / "governance/abc_phase10_exit_review.v1.json").read_text(encoding="utf-8"))
    print(json.dumps(validate(ROOT, packet), sort_keys=True))
    return 3 if args.acceptance_check else 0


if __name__ == "__main__":
    raise SystemExit(main())
