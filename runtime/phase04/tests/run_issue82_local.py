"""Run the strict local Issue #82 trace/recovery suite and reject skips."""
import os
import sys
import unittest

from ci_pg_fixture import validate_fixture_env

TEST_MODULES = (
    "test_issue82_eng06_correlated_boundary",
    "test_phase04_public_entry_recovery",
    "test_issue82_redrive",
    "test_eng03_durable_pipeline.ENG03PipelineTests.test_issue82_one_correlated_review_lane_and_eng06_hold",
)


def require_local_dsns():
    try:
        return validate_fixture_env(os.environ)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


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
