---
name: studio-visual-qualification
description: Reproduce ABC Stage 07 fixture-only input quality and zero-leakage visual QA; never certify a real image, device, or release.
---

# ABC Stage 07 visual qualification

- **ID/version:** ABC-L07-03-LOCAL-01 / 1.0 (7 December 2026, development evidence).
- **Owner and review:** ABC Engineering runs this skill; only an independent authorized specialist can attest professional visual quality. A target device requires a separate actual device run.
- **Source:** [Phase 07 qualification packet](../../docs/05-delivery/ABC_PHASE07_STUDIO_QUALIFICATION_FA.md).
- **Inputs:** exact checked-out candidate/commit, pinned phase04 dependencies, built-in generated RGB tiles, fixed masks and the two existing bounded variants. No arguments for external media, user files, identifiers, or services.
- **Output:** deterministic report with per-variant bounds and a digest of all case observations; neither pixel bytes nor release authority. `--details` emits individual cases without bytes.
- **Stop:** if a control is not detected, any locked pixel changes, the report differs from the pinned one, or the task requires actual/customer data or device sign-off. Investigate changes before regenerating evidence; never update it to hide a regression.
- **Rollback and reuse:** this code is offline only, with no schema or runtime state changes. Drop the validation-only branch to return to the exact parent. When reusing, keep synthetic inputs independent and rerun destination-specific tests. This is not a validation kit for identity continuity, anatomy, credentials or production readiness.

From `runtime/phase04`, after installing its pinned dependencies:

```sh
python -m experiments.phase07_visual.studio_qualification --check
python -m unittest discover -s tests -p test_studio_qualification.py -v
```

Example: the protected control changes a single channel of one pixel in the artificial protected patch. The report must detect **both** an exterior change and a protected-patch change and return `FAILED`. A clean case must still return `REQUIRES_REVIEW`.
