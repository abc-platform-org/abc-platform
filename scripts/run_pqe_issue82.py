"""Run strict, locally-scoped #82 acceptance using the owner's pinned PQE."""
import json
from pathlib import Path
import subprocess
import sys

from pqe.config import parse_config
from pqe.orchestrator import RunOptions, run_pipeline

ROOT=Path(__file__).resolve().parents[1]
ENGINE="b6065ee7c613a3f3f4d67311718cdf14a9dd85ad"

def run(out, engine_checkout):
    actual=subprocess.check_output(["git","-C",str(engine_checkout),"rev-parse","HEAD"],text=True).strip()
    if actual!=ENGINE:
        raise SystemExit("wrong owner PQE commit")
    import pqe
    if not Path(pqe.__file__).resolve().is_relative_to((engine_checkout/"src").resolve()):
        raise SystemExit("wrong owner PQE import source")
    config={
        "project":{"name":"ABC-ISSUE82","goal":"Strict local CI-only 12-case correlated synthetic workflow; not formal phase acceptance"},
        "pytest":{"enabled":False},
        "commands":[
            {"id":"strict_issue82","title":"Twelve actual cases, no skips",
             "argv":[sys.executable,"tests/ci_pg_fixture.py","exec","--",sys.executable,"tests/run_issue82_local.py"],
             "cwd":"runtime/phase04","dimension":"FUNCTIONAL","timeout_s":240},
        ],
        "goals":[{"id":"ISSUE82-CI-ONLY","title":"Strict disposable PostgreSQL16 12-case replay",
                  "hard_gate":True,"criteria":[{"kind":"check","check":"command.strict_issue82"}]}],
    }
    report=run_pipeline(parse_config(config,ROOT),RunOptions(only=["commands"],out_dir=out,extra_report={
        "abc_exact_commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        "pqe_exact_commit":actual,"acceptance_scope":"CI_ONLY_DISPOSABLE_PG16",
        "formal_phase_acceptance":False,"production_release_approved":False}))
    print(json.dumps({"decision":report["decision"],"goals":[{"id":g["goal_id"],"status":g["status"]} for g in report["goals"]]}))
    if report["decision"]["decision"]!="GO" or not all(g["status"]=="MET" for g in report["goals"]):
        raise SystemExit("strict local Issue82 acceptance not met")

if __name__=="__main__":
    if len(sys.argv)!=3:
        raise SystemExit("usage: run_pqe_issue82.py OUTPUT OWNER_PQE_CHECKOUT")
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
