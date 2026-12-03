"""Validate the P04-09 fixture; no production outcome follows from a pass."""
import unittest

from experiments.loopback_recovery_baseline import latency, run


class LoopbackRecoveryBaselineTests(unittest.TestCase):
    def test_percentile_nearest_rank(self):
        self.assertEqual(latency([i * 1_000_000 for i in range(100, 0, -1)]),
                         {"requests": 100, "p50_ms": 50, "p95_ms": 95, "p99_ms": 99})

    def test_invalid_fixture_configuration_refused(self):
        for args in ({"workers": 9}, {"sessions": 0}, {"replays": 1}, {"sessions": True}):
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, "outside bounds"):
                run(**args)

    def test_concurrent_replays_restore_and_boundary(self):
        result = run(sessions=4, replays=3, workers=3)
        self.assertEqual(result["restored_row_counts"],
                         {"sessions": 4, "outbox": 4, "state_audit": 8, "idempotency": 8,
                          "fixture_jobs": 0})
        self.assertEqual({k:v["requests"] for k,v in result["latency"].items()},
                         {"create": 12, "pause": 12, "denied": 16, "read_after_restore": 4,
                          "replay_after_restore": 8})
        self.assertTrue(result["invariants_verified"])
        self.assertFalse(result["managed_slo_verified"])
        self.assertFalse(result["production_release_approved"])
        self.assertFalse(result["phase04_complete"])
