---
name: private-visual-trial-intake
description: Check the metadata for a proposed private ABC Phase 07 visual trial without processing media or granting authority.
---

# Private visual trial intake
- **ID:** ABC-L07-PRIVATE-TRIAL-INTAKE-v1. **Owner:** ABC Engineering. A data steward, device operator and independent specialist take separate responsibilities.
- **Source:** [private trial start gate](../../docs/05-delivery/ABC_PHASE07_PRIVATE_TRIAL_INTAKE_FA.md).
- **Input:** redacted local JSON only, not people, images, links, personal identifiers or original rights records. Pin the sorted cohort index and session SHA-256 using the review preflight canonical serializer.
- **Output:** private aggregate blockers or structure-only status. This utility never verifies an issuer, identities, consent originals, reviewer qualifications, storage controls or safe deletion. Never interpret it as admission permission.
- **Stop:** missing, invalid or withdrawn permission, unclear use rights, storage outside the approved device, missing scope, stale candidate, conflict of reviewer, or mismatched source must stop real processing. Check the authoritative permission again before processing and presentation. Do not share or download sources without authority.
- **Rollback:** remove this metadata-only experiment or restore draft #185. No runtime, expiry enforcement in hosting, schema, storage migration or spending changes.

From runtime/phase04:

```sh
python -m experiments.phase07_visual.trial_intake experiments/phase07_visual/trial_intake.synthetic.v1.json --at 2026-12-07T13:00:00Z
PYTHONPATH="$PWD/tests" python -m unittest test_trial_intake test_review_preflight
```

The supplied sample returns HOLD and exit 1. A structure match is not a real grant or release decision.
