"""Admission tests for the twelve browser/PG scenarios skipped by Foundation."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]


class BrowserPGWorkflowTests(unittest.TestCase):
    def test_foundation_has_required_nonoptional_owner_pqe_browser_pg_replay(self):
        job = yaml.safe_load((ROOT / ".github/workflows/phase04-foundation.yml").read_text())["jobs"]["foundation"]
        self.assertEqual(job["runs-on"],"ubuntu-24.04",
                         "pinned Playwright 1.56.0 must not drift to unsupported Ubuntu 26.04")
        steps = job["steps"]
        browser = [i for i,s in enumerate(steps) if "scripts/run_pqe_browser_pg.py" in s.get("run","")]
        self.assertEqual(len(browser), 1, "twelve Chromium/PG paths have no strict owner-PQE replay")
        step = steps[browser[0]]
        self.assertNotIn("continue-on-error", step)
        self.assertNotIn("if", step)
        self.assertIn("ABC_CALENDAR_BROWSER", step.get("env",{}))
        self.assertIn("owner-pqe/src", step["env"]["PYTHONPATH"])
        install = [i for i,s in enumerate(steps) if "playwright==1.56.0" in s.get("run","") and "playwright install --with-deps chromium" in s.get("run","")]
        self.assertEqual(len(install),1)
        self.assertLess(install[0],browser[0])
        uploads = [i for i,s in enumerate(steps) if s.get("with",{}).get("path")=="pqe-browser-pg/"]
        self.assertEqual(len(uploads),1)
        audit=steps[uploads[0]-1]
        self.assertIn("ci_pg_fixture.py audit-artifacts",audit["run"])
        self.assertIn("steps."+audit["id"]+".outcome == 'success'",steps[uploads[0]]["if"])

class BrowserPGAdmissionTests(unittest.TestCase):
    def setUp(self):
        import run_pqe_browser_pg as replay
        self.replay=replay
        replay.configure_paths()
        from ci_pg_fixture import generate_fixture_env
        self.env=generate_fixture_env()

    def test_actual_inventory_resolves_exactly_twelve_identities(self):
        self.assertEqual(self.replay.load_inventory().countTestCases(),12)

    def test_missing_browser_and_non_executable_refused(self):
        for value in ("", "relative/chromium", "/nonexistent/chromium"):
            with self.subTest(value=value),self.assertRaisesRegex(ValueError,"browser executable"):
                self.replay.require_scoped_fixture_and_browser(dict(self.env,ABC_CALENDAR_BROWSER=value))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"nonexecutable";p.touch(mode=0o600)
            with self.assertRaisesRegex(ValueError,"invalid browser"):
                self.replay.require_scoped_fixture_and_browser(dict(self.env,ABC_CALENDAR_BROWSER=str(p)))

    def test_missing_pg_not_admitted_even_with_browser_path(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"probe";p.touch(mode=0o700)
            with self.assertRaisesRegex(ValueError,"fixture DSN|fixture environment"):
                self.replay.require_scoped_fixture_and_browser({"ABC_CALENDAR_BROWSER":str(p)})

    def test_no_false_green_for_skip_failure_or_short_count(self):
        def result(n,skipped,passed):
            return SimpleNamespace(testsRun=n,skipped=skipped,wasSuccessful=lambda:passed)
        self.assertFalse(self.replay.admit_result(result(12,[object()],True)))
        self.assertFalse(self.replay.admit_result(result(11,[],True)))
        self.assertFalse(self.replay.admit_result(result(12,[],False)))
        self.assertTrue(self.replay.admit_result(result(12,[],True)))
