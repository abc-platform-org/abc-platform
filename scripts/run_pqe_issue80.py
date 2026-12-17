"""Exact-owner-engine PQE replay for the #80 review packet only."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = "b6065ee7c613a3f3f4d67311718cdf14a9dd85ad"


def strict_review_tests():
    # Use real unittest discovery and reject missing, skipped, or failed tests.
    sys.path.insert(0, str(ROOT / "runtime/phase04"))
    suites = unittest.TestSuite()
    for folder, pattern, expected in (
        ("scripts", "test_issue80_handoff_crosswalk.py", 15),
        ("runtime/phase04/tests", "test_engine_handoff_ownership_review.py", 4),
    ):
        loader = unittest.TestLoader()
        suite = loader.discover(str(ROOT / folder), pattern=pattern)
        if loader.errors or suite.countTestCases() != expected:
            raise SystemExit("review test inventory changed or import failed")
        suites.addTests(suite)
    result = unittest.TextTestRunner(verbosity=2).run(suites)
    return 0 if result.wasSuccessful() and result.testsRun == 19 and not result.skipped else 1


def run(out, engine_checkout):
    import pqe
    from pqe.config import parse_config
    from pqe.orchestrator import RunOptions, run_pipeline

    actual = subprocess.check_output(["git","-C",str(engine_checkout),"rev-parse","HEAD"],text=True).strip()
    if actual != ENGINE or not Path(pqe.__file__).resolve().is_relative_to((engine_checkout/"src").resolve()):
        raise SystemExit("wrong owner PQE source")
    commands = [
        {"id":"review_tests","title":"Exactly 19 real review-only regressions, no skips",
         "argv":[sys.executable,"scripts/run_pqe_issue80.py","--self-tests"],"dimension":"FUNCTIONAL","timeout_s":120},
        {"id":"review_crosswalk","title":"Deterministic crosswalk and exact reviewed HEAD source fence",
         "argv":[sys.executable,"scripts/build_issue80_handoff_crosswalk.py","--check"],"dimension":"FUNCTIONAL","timeout_s":120},
    ]
    config = {"project":{"name":"ABC-ISSUE80","goal":"Repeat review packet checks; never grant runtime or architecture authority"},
              "pytest":{"enabled":False},"commands":commands,
              "goals":[{"id":"ISSUE80-REVIEW-ONLY","title":"All review-only checks pass", "hard_gate":True,
                        "criteria":[{"kind":"check","check":"command."+c["id"]} for c in commands]}]}
    report = run_pipeline(parse_config(config,ROOT), RunOptions(only=["commands"],out_dir=out,extra_report={
        "abc_exact_commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        "pqe_exact_commit":actual,"acceptance_scope":"REVIEW_PACKET_ONLY","formal_phase_acceptance":False,
        "architecture_approval":False,"runtime_dispatch_authorized":False}))
    print(json.dumps({"decision":report["decision"],"goals":[{"id":g["goal_id"],"status":g["status"]} for g in report["goals"]]}))
    return 0 if report["decision"]["decision"]=="GO" and all(g["status"]=="MET" for g in report["goals"]) else 1


if __name__=="__main__":
    if sys.argv[1:]==["--self-tests"]:
        raise SystemExit(strict_review_tests())
    if len(sys.argv)!=3:
        raise SystemExit("usage: run_pqe_issue80.py OUTPUT OWNER_PQE_CHECKOUT")
    raise SystemExit(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve()))
