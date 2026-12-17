"""Run the strict local Issue #82 trace/recovery suite and reject skips."""
import os
import sys
import unittest

from psycopg.conninfo import conninfo_to_dict


ROLE_BY_DSN = {
    "ADMIN_DSN": "postgres",
    "DSN": "abc_app",
    "WORKER_DSN": "abc_worker",
    "ORCHESTRATOR_DSN": "abc_orchestrator",
    "ANSWER_WORKER_DSN": "abc_answer_worker",
    "ENG03_DSN": "abc_eng03_worker",
    "PIPELINE_DSN": "abc_pipeline_worker",
    "ENG04_LOGIN_DSN": "abc_eng04_ci_login",
    "ENG05_LOGIN_DSN": "abc_eng05_ci_login",
    "ENG06_LOGIN_DSN": "abc_eng06_ci_login",
}
TEST_MODULES = (
    "test_issue82_eng06_correlated_boundary",
    "test_phase04_public_entry_recovery",
    "test_issue82_redrive",
    "test_eng03_durable_pipeline.ENG03PipelineTests.test_issue82_one_correlated_review_lane_and_eng06_hold",
)


def require_local_dsns():
    if os.environ.get("ABC_ENV") != "LOCAL_INTEGRATION_ONLY":
        raise SystemExit("requires disposable local integration only")
    if os.environ.get("PGHOSTADDR") or os.environ.get("PGSERVICE"):
        raise SystemExit("unset PostgreSQL endpoint environment overrides")
    endpoints = set()
    supplied = {}
    for suffix, role in ROLE_BY_DSN.items():
        name = "ABC_TEST_PG_" + suffix
        try:
            cfg = conninfo_to_dict(os.environ[name])
        except Exception:
            raise SystemExit("missing or invalid fixture DSN: "+name) from None
        if (cfg.get("host") not in {"127.0.0.1","::1"}
                or cfg.get("dbname") != "abc_phase04_ci" or cfg.get("user") != role
                or set(cfg) - {"dbname","host","port","user","password"}
                or not (cfg.get("port") or "").isdigit()):
            raise SystemExit("only an explicit loopback fixture DSN is permitted: "+name)
        endpoints.add((cfg["host"], cfg["port"]))
        supplied[suffix] = os.environ[name]
    if len(endpoints) != 1:
        raise SystemExit("all fixture roles must use the same local PostgreSQL port")
    return supplied


def main():
    require_local_dsns()
    suite = unittest.defaultTestLoader.loadTestsFromNames(TEST_MODULES)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.testsRun != 12 or result.skipped:
        print("not all twelve local Issue #82 cases executed", file=sys.stderr)
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
