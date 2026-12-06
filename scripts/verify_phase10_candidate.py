"""Rebuild the UI snapshot and inventory evidence from synthetic code; no release authority."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from validate_full_launch_scope import check as check_launch
from validate_phase10_exit_review import validate

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime/phase04"
FILES = {
    "experiments.phase10_salon.rehearse_exit_paths":
        "governance/abc_phase10_exit_paths_rehearsal.v1.review.json",
    "experiments.phase10_salon.export_pulse_snapshot":
        "prototypes/phase03/reference-workspace/studio-workspace/fixture-pulse.js",
    "experiments.phase10_salon.rehearse_materials":
        "governance/abc_phase10_fixture_material_reservation.v1.review.json",
}


def check():
    for module, path in FILES.items():
        generated = subprocess.check_output([sys.executable, "-m", module], cwd=RUNTIME)
        if generated != (ROOT / path).read_bytes():
            raise ValueError(f"Reproduction differs: {path}")
    close = json.loads((ROOT / "governance/abc_phase10_exit_review.v1.json").read_text())
    return {"fixture_artifacts_identical": list(FILES.values()), "scope_coverage": check_launch(ROOT),
            "phase10": validate(ROOT, close), "live_or_release_authority": False}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--acceptance-check", action="store_true")
    args = cli.parse_args()
    print(json.dumps(check(), sort_keys=True))
    return 3 if args.acceptance_check else 0


if __name__ == "__main__":
    raise SystemExit(main())
