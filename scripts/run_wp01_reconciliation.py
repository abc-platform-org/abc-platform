"""Exact-source owner PQE replay of recovered WP01 functionality; synthetic only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
RUNTIME=ROOT/"runtime/phase04"
ENGINE="b6065ee7c613a3f3f4d67311718cdf14a9dd85ad"


def strict_tests(names, count):
    sys.path[:0]=[str(RUNTIME),str(RUNTIME/"tests"),str(ROOT/"scripts")]
    loader=unittest.TestLoader()
    suite=loader.loadTestsFromNames(names)
    if loader.errors or suite.countTestCases()!=count:
        raise SystemExit("strict suite identity/count drift")
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.testsRun==count and not result.skipped and result.wasSuccessful() else 1


def run(out,engine_checkout):
    import pqe
    from pqe.config import parse_config
    from pqe.orchestrator import RunOptions,run_pipeline
    actual=subprocess.check_output(["git","-C",str(engine_checkout),"rev-parse","HEAD"],text=True).strip()
    if actual!=ENGINE or not Path(pqe.__file__).resolve().is_relative_to((engine_checkout/"src").resolve()):
        raise SystemExit("wrong owner PQE source")
    def command(name,argv,cwd=".",timeout=90):
        return {"id":name,"title":name,"argv":[sys.executable,*argv],"cwd":cwd,"dimension":"FUNCTIONAL","timeout_s":timeout}
    commands=[
      command("phase04_historical_provenance",["scripts/run_project_quality.py",str(ROOT),"--historical-a2","validate_phase04_integration_baseline"]),
      command("phase04_current_provenance",["scripts/validate_phase04_current_baseline.py"]),
      command("pr_public_index",["scripts/wp01_review_gate.py","public-provenance"]),
      command("independent_review_admission_negative_probes",["scripts/test_wp01_review_gate.py"]),
      command("checkpoint",["-m","experiments.phase05_profiles.checkpoint_acceptance"],"runtime/phase04"),
      command("resume_pg",[str(RUNTIME/"tests/ci_pg_fixture.py"),"exec","--",sys.executable,str(ROOT/"scripts/run_wp01_resume_pg.py")],timeout=180),
      command("pilot_graph",["-m","experiments.phase05_profiles.build_pilot_preview","--check"],"runtime/phase04"),
      command("ux_restore",["-m","experiments.phase05_profiles.verify_pilot_browser"],"runtime/phase04",180),
      command("consultation_regression",[str(Path(__file__).resolve()),"--consultation"]),
      command("historical_hold",[str(Path(__file__).resolve()),"--historical"]),
    ]
    cfg={"project":{"name":"ABC-WP01-RECONCILIATION","goal":"Recovered source function, offline review only"},
         "pytest":{"enabled":False},"commands":commands,
         "goals":[{"id":"WP01-RECOVERED-FUNCTIONS","title":"All recovered functions actually execute","hard_gate":True,
                   "criteria":[{"kind":"check","check":"command."+c["id"]} for c in commands]}]}
    report=run_pipeline(parse_config(cfg,ROOT),RunOptions(only=["commands"],out_dir=out,extra_report={
        "abc_exact_commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        "abc_exact_tree":subprocess.check_output(["git","rev-parse","HEAD^{tree}"],cwd=ROOT,text=True).strip(),
        "pqe_exact_commit":actual,"acceptance_scope":"SYNTHETIC_LOCAL_RECONCILIATION_ONLY",
        "independent_acceptance":False,"production_release_approved":False}))
    print(json.dumps({"decision":report["decision"],"goals":[{"id":g["goal_id"],"status":g["status"]} for g in report["goals"]]}))
    return 0 if report["decision"]["decision"]=="GO" and all(g["status"]=="MET" for g in report["goals"]) else 1


if __name__=="__main__":
    if sys.argv[1:]==["--consultation"]:
        raise SystemExit(strict_tests(["test_eng02_consultation","test_eng02_answer_conflicts",
            "test_phase05_golden_profile_review","test_phase05_pilot_preview","test_phase05_review_packet"],36))
    if sys.argv[1:]==["--historical"]:
        raise SystemExit(strict_tests(["test_wp01_historical"],3))
    if len(sys.argv)!=3:
        raise SystemExit("usage: run_wp01_reconciliation.py OUTPUT OWNER_PQE_CHECKOUT")
    raise SystemExit(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve()))
