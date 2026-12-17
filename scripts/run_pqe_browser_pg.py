"""Strict review-only browser + disposable PostgreSQL replay for prior 12 skips."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
RUNTIME=ROOT/"runtime/phase04"
TESTS=RUNTIME/"tests"
ENGINE="b6065ee7c613a3f3f4d67311718cdf14a9dd85ad"
# Exact identities from #225 foundation job 154343676198.
BROWSER_CASES=(
 "test_appointment_consultation.AppointmentConsultation.test_browser_assigned_specialist_opens_agenda_and_replays_after_reload",
 "test_calendar_agenda.BranchAgenda.test_calendar_list_open_and_updates_after_move_in_browser",
 "test_calendar_booking_choices.BookingChoices.test_browser_dropdown_booking_race_refresh_and_agenda",
 "test_calendar_clients.ClientWorkspace.test_clients_navigation_search_and_history_in_two_languages",
 "test_calendar_workspace.CalendarWorkspace.test_live_booking_lost_response_conflict_lookup_reschedule_and_access",
 "test_canonical_consent_preview.CanonicalConsentPreview.test_browser_crosses_the_canonical_gate_with_independent_revocation",
 "test_client_registration.ClientRegistration.test_browser_new_customer_lost_reply_and_linked_booking",
 "test_synthetic_capture_quality.CaptureQualityIntegration.test_browser_retake_replaces_only_synthetic_input_and_revocation_denies",
 "test_synthetic_consent_lab.SyntheticConsentLab.test_browser_client_reviewer_specialist_and_instant_revocation",
 "test_synthetic_original_custody.SyntheticOriginalCustody.test_browser_lost_reply_reload_replacement_and_revocation",
 "test_synthetic_private_preview.SyntheticPrivatePreview.test_browser_independent_storage_and_removal_on_revocation",
 "test_synthetic_studio_core.StudioCoreJourney.test_specialist_switches_between_two_private_verified_variants",
)


def configure_paths():
    for path in (RUNTIME,TESTS):
        if str(path) not in sys.path:
            sys.path.insert(0,str(path))


def require_scoped_fixture_and_browser(env):
    configure_paths()
    from ci_pg_fixture import validate_fixture_env
    validate_fixture_env(env)
    browser=env.get("ABC_CALENDAR_BROWSER","")
    if not browser:
        raise ValueError("explicit browser executable is required")
    path=Path(browser)
    if not path.is_absolute() or not path.is_file() or not os.access(path,os.X_OK):
        raise ValueError("invalid browser executable")
    return path


def load_inventory():
    configure_paths()
    loader=unittest.TestLoader()
    suite=loader.loadTestsFromNames(BROWSER_CASES)
    if loader.errors or suite.countTestCases()!=12 or len(set(BROWSER_CASES))!=12:
        raise ValueError("twelve exact browser cases could not be loaded")
    def identities(tests):
        for test in tests:
            if isinstance(test,unittest.TestSuite):
                yield from identities(test)
            else:
                yield test.id()
    if list(identities(suite))!=list(BROWSER_CASES):
        raise ValueError("browser case identity drift")
    return suite


def admit_result(result):
    return result.testsRun==12 and not result.skipped and result.wasSuccessful()


def execute():
    try:
        require_scoped_fixture_and_browser(os.environ)
        suite=load_inventory()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not admit_result(result):
        print("strict browser PG replay incomplete, failed, or skipped",file=sys.stderr)
        return 1
    return 0


def owner_pqe(out,engine_checkout):
    import pqe
    from pqe.config import parse_config
    from pqe.orchestrator import RunOptions,run_pipeline
    actual=subprocess.check_output(["git","-C",str(engine_checkout),"rev-parse","HEAD"],text=True).strip()
    if actual!=ENGINE or not Path(pqe.__file__).resolve().is_relative_to((engine_checkout/"src").resolve()):
        raise SystemExit("wrong owner PQE source")
    commands=[
     {"id":"browser_admission","title":"Strict browser admission and workflow regressions",
      "argv":[sys.executable,"-m","unittest","discover","-s","scripts","-p","test_browser_pg_contract.py","-v"],"dimension":"FUNCTIONAL","timeout_s":90},
     {"id":"browser_pg_replay","title":"All 12 actual Chromium plus PG16 cases, no skips",
      "argv":[sys.executable,str(TESTS/"ci_pg_fixture.py"),"exec","--",sys.executable,str(ROOT/"scripts/run_pqe_browser_pg.py"),"--execute"],
      "cwd":"runtime/phase04","dimension":"FUNCTIONAL","timeout_s":480},
    ]
    cfg={"project":{"name":"ABC-BROWSER-PG","goal":"Execute previously skipped browser and PG fixtures; not physical-device or phase acceptance"},
         "pytest":{"enabled":False},"commands":commands,
         "goals":[{"id":"BROWSER-PG-CI-ONLY","title":"All twelve previous Foundation skips actually execute","hard_gate":True,
                   "criteria":[{"kind":"check","check":"command."+c["id"]} for c in commands]}]}
    report=run_pipeline(parse_config(cfg,ROOT),RunOptions(only=["commands"],out_dir=out,extra_report={
        "abc_exact_commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        "pqe_exact_commit":actual,"acceptance_scope":"CI_SYNTHETIC_CHROMIUM_PG16_ONLY",
        "physical_device_acceptance":False,"formal_phase_acceptance":False,"production_release_approved":False}))
    print(json.dumps({"decision":report["decision"],"goals":[{"id":g["goal_id"],"status":g["status"]} for g in report["goals"]]}))
    return 0 if report["decision"]["decision"]=="GO" and all(g["status"]=="MET" for g in report["goals"]) else 1


if __name__=="__main__":
    if sys.argv[1:]==["--execute"]:
        raise SystemExit(execute())
    if len(sys.argv)!=3:
        raise SystemExit("usage: run_pqe_browser_pg.py OUTPUT OWNER_PQE_CHECKOUT")
    raise SystemExit(owner_pqe(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve()))
