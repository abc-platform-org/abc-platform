"""Keep the local browser candidate aligned with the Python synthetic reference."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from experiments.phase07_visual.live_device import build


class LiveDeviceColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = build.build_cases()

    def test_bundle_has_only_sources_guides_and_reference_metadata(self):
        bundle = build.build_html(self.corpus)
        raw = bundle.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
        pack = json.loads(raw)
        self.assertEqual(pack["version"], build.VERSION)
        self.assertEqual(set(pack["cases"]), set(build.SERVE_KEYS))
        allowed = {"key", "width", "height", "capability", "rgb_b64", "guidance", "expected"}
        for fixture in pack["cases"].values():
            self.assertEqual(set(fixture), allowed)
            for expected in fixture["expected"].values():
                self.assertEqual(set(expected), {"status", "reason", "digest", "changed_inside"})
        self.assertIn("connect-src 'none'", bundle)
        self.assertNotIn("<input type=\"file\"", bundle)

    @unittest.skipUnless(shutil.which("node"), "Node required for cross-language parity")
    def test_exact_output_bytes_and_denials_against_python(self):
        with tempfile.TemporaryDirectory() as root:
            fixture_path = Path(root)/"reference.json"
            fixture_path.write_text(json.dumps(self.corpus), encoding="utf-8")
            script = build.HERE/"verify_parity.mjs"
            report = subprocess.run(["node", str(script), str(fixture_path)], capture_output=True,
                                    text=True, timeout=45, check=True)
            self.assertIn('{"preview":96,"stopped":24}',report.stdout)
