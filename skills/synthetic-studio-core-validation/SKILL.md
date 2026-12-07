---
name: synthetic-studio-core-validation
description: Reproduce all four local Phase 07 visual boundaries on approved synthetic originals.
---

# Synthetic Studio core verification

Asset ABC-SK-STUDIO-CORE-01 v1.0. Recovery: PR 177, f8b71137. Engineering-owned sandbox evidence, not independent sign-off.

1. Build the exact disposable Phase 04 environment without real photos or model credentials; set ABC_CALENDAR_BROWSER and synthetic PostgreSQL DSNs. From runtime/phase04 with tests on PYTHONPATH, run python -m unittest -v test_synthetic_studio_core test_synthetic_private_preview.
2. Prove explicit mask scope, two supported alternatives, separate composition and independent decoded-pixel QA. A deliberate mask violation and an unrecognized variant must fail. Verify stored variant IDs and reports bind to the same immutable source, and that switching/purpose withdrawal does not display stale pixels.
3. Run python -m experiments.phase07_visual.studio_calibration_measurement to record CPU-only measurements for two cards crossed with two styles. Record exact commit and environment. Never report these values as device SLO or production capacity.
4. Stop on any region leak, access crossover, or an attempted real image/model call. Disable the test harness and discard the temporary database when rolling back.
