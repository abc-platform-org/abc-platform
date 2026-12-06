"""Audit launch baseline coverage. This command cannot authorize release."""
import argparse
import csv
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def no_duplicates(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate key")
        obj[k] = v
    return obj


def check(root=ROOT):
    manifest = json.loads((root/"governance/abc_launch_full_scope.v1.json").read_text(),
                          object_pairs_hook=no_duplicates)
    trace = (root/"docs/05-delivery/REQUIREMENTS_TRACEABILITY.md").read_text()
    registry = (root/"docs/02-architecture/ENGINE_REGISTRY.md").read_text()
    with (root/"docs/01-product/phase-01/SERVICE_PACK_COVERAGE.csv").open(newline="") as f:
        families = [row["family"] for row in csv.DictReader(f)]
    sets = {
        "features": re.findall(r"^\| (ABC-F\d+) ", trace, re.M),
        "studio": re.findall(r"^\| (AIS-\d+) \|", trace, re.M),
        "engines": re.findall(r"^\| (ENG-\d+) \|", registry, re.M),
        "prd": re.findall(r"^\| (PRD-\d+) \|", trace, re.M),
        "services": families,
        "workflows": [f"WF-{i:02d}" for i in range(1, 13)],
    }
    if manifest["schema"] != "abc.launch.full-scope-a-to-b.v1" or manifest["state"] != "HOLD":
        raise ValueError("invalid baseline state")
    if manifest["candidate"] is not None or set(manifest["external_blockers"]) != {"ISSUE-63","ISSUE-79"}:
        raise ValueError("invalid authority boundary")
    if set(manifest["groups"]) != set(sets):
        raise ValueError("invalid scope groups")
    req_tests = dict(re.findall(r"\| (PRD-\d+) \| [^|]+ \| ([^ |]+) \|", trace))
    ids = set()
    for kind, expected in sets.items():
        rows = manifest["groups"][kind]
        key = "source_name" if kind == "services" else "id"
        got = [row[key] for row in rows]
        if len(got) != len(set(got)) or set(got) != set(expected):
            raise ValueError(f"{kind}: coverage mismatch")
        for row in rows:
            if row["id"] in ids or row["launch_required"] is not True or row["acceptance"] != "OPEN":
                raise ValueError(f"{kind}: duplicate id, removed scope or unsigned acceptance")
            if not row["criterion"].strip():
                raise ValueError(f'{row["id"]}: missing criterion')
            ids.add(row["id"])
            if kind == "prd" and req_tests[row["id"]] != row["test_id"]:
                raise ValueError(f'{row["id"]}: test pin mismatch')
    return {k:len(v) for k,v in sets.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-check", action="store_true")
    args = parser.parse_args()
    try:
        counts = check()
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2,f"Invalid baseline: {error}\n")
    print(json.dumps({"scope_coverage":counts,"release":"HOLD","not_an_acceptance":True},
                     sort_keys=True))
    return 3 if args.release_check else 0


if __name__ == "__main__":
    raise SystemExit(main())
