"""Run the strict local Issue #82 trace/recovery suite and reject skips."""
import os
from pathlib import Path
import sys
import unittest

# The standalone script begins on tests/, while hosted CI's PYTHONPATH
# points to the owner PQE source. Resolve ABC from the checkout, not cwd,
# and preserve both import paths for the fresh worker processes.
RUNTIME_ROOT = str(Path(__file__).resolve().parents[1])
if RUNTIME_ROOT not in sys.path:
    sys.path.insert(0, RUNTIME_ROOT)
existing_pythonpath = os.environ.get("PYTHONPATH", "")
os.environ["PYTHONPATH"] = os.pathsep.join(
    [RUNTIME_ROOT] + [p for p in existing_pythonpath.split(os.pathsep) if p and p != RUNTIME_ROOT]
)

from ci_pg_fixture import require_local_dsns

TEST_MODULES = (
    "test_issue82_eng06_correlated_boundary",
    "test_phase04_public_entry_recovery",
    "test_issue82_redrive",
    "test_eng03_durable_pipeline.ENG03PipelineTests.test_issue82_one_correlated_review_lane_and_eng06_hold",
)


def main():
    require_local_dsns()
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(TEST_MODULES)
    if loader.errors or suite.countTestCases() != 12:
        print("strict Issue #82 inventory failed to resolve exactly twelve real tests", file=sys.stderr)
        for error in loader.errors:
            print(error, file=sys.stderr)
        return 1
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.testsRun != 12 or result.skipped:
        print("not all twelve local Issue #82 cases executed", file=sys.stderr)
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
