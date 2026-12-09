"""Run Phase 7 fresh-raster guards in the existing local foundation suite."""
from pathlib import Path
import shutil
import subprocess
import unittest

RUNTIME = Path(__file__).resolve().parents[1]
LIVE = RUNTIME / "experiments" / "phase07_visual" / "live_capture"


class LiveCaptureContractTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node not available for browser contract tests")
    def test_node_capture_and_matte_contracts(self):
        result = subprocess.run(
            ["node", "--test", str(LIVE / "session.test.mjs"), str(LIVE / "matte.test.mjs")],
            cwd=LIVE,
            capture_output=True,
            text=True,
            timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
