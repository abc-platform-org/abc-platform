"""Guard migration evidence against missing, duplicated and renumbered IDs."""
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from a1_verify_adapter_runtime_bindings import REGISTRY, build, validate_migration_sequence


class MigrationInventoryTests(unittest.TestCase):
    def setUp(self):
        self.files = [Path(f"{i:04d}_fixture.sql") for i in range(1, 35)]
        self.files[30] = Path("0031_a1_six_adapter_bridge_quarantine.sql")

    def test_contiguous_append_is_allowed(self):
        validate_migration_sequence(self.files)
        validate_migration_sequence(self.files + [Path("0035_append.sql")])

    def test_missing_duplicate_or_reordered_number_stops(self):
        cases = (
            self.files[:27] + self.files[28:],
            self.files[:28] + [Path("0028_duplicate.sql")] + self.files[28:],
            self.files[:28] + [self.files[29], self.files[28]] + self.files[30:],
        )
        for files in cases:
            with self.subTest(files=files):
                with self.assertRaisesRegex(ValueError, "missing, duplicated, or out of order"):
                    validate_migration_sequence(files)

    def test_retitled_quarantine_anchor_stops(self):
        self.files[30] = Path("0031_replacement.sql")
        with self.assertRaisesRegex(ValueError, "quarantine anchor changed"):
            validate_migration_sequence(self.files)

    def test_existing_quarantine_registry_has_no_executable_route(self):
        report = build()
        self.assertEqual(len(report["adapters"]), 6)
        self.assertEqual(report["complete_verified_runtime_bindings"], 0)
        self.assertTrue(all(not row["live_route"] for row in report["adapters"]))
        self.assertFalse(report["a1_closure_authorized"])

    def test_enabled_or_missing_release_controls_fail_closed(self):
        for target, key, value in (
            ("adapter", "runtime_enabled", True),
            ("adapter", "runtime_enabled", None),
            ("registry", "customer_release_approved", True),
            ("registry", "live_dispatch_enabled", None),
        ):
            with self.subTest(target=target, key=key, value=value), TemporaryDirectory() as tmp:
                doc = json.loads(REGISTRY.read_text())
                row = doc["adapters"][0] if target == "adapter" else doc
                if value is None:
                    del row[key]
                else:
                    row[key] = value
                replacement = Path(tmp) / "registry.json"
                replacement.write_text(json.dumps(doc))
                with patch("a1_verify_adapter_runtime_bindings.REGISTRY", replacement):
                    with self.assertRaisesRegex(ValueError, "quarantine or release boundary"):
                        build()
