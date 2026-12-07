---
name: visual-review-packet-preflight
description: Check structure, traceability and non-authorizing review posture for the ABC Phase 07 visual review packet.
---

# Visual review packet preflight

- **ID:** ABC-L07-03-REVIEW-PACKET-v1 (2026-12-07).
- **Owners:** ABC Engineering runs checks; authorized data steward, target-device operator and independent specialist provide separate receipts through the approved private evidence channel.
- **Source and scope:** [review package](../../docs/05-delivery/ABC_PHASE07_REPRESENTATIVE_REVIEW_FA.md). Redacted local JSON metadata only. No images, names, tokens, network access or direct source verification.
- **Binding:** SHA-256 over sorted-key, compact ASCII JSON. Context binds exact build, artifact, cohort, protocol, device and predeclared coverage-plan digest. Device and specialist receipts also refer to the digest of the ordered samples and controls. Signatures, timing, independence and rights per sample are reviewed separately in the approved evidence system.
- **Outcome:** exit 1 is HOLD, 2 is invalid, 0 means structure and submitted claims match. No claim is independently verified by this tool. All ingest, release and phase authority fields remain false.
- **Stop:** Do not open or process actual images if rights, approved storage scope, custody, local candidate or authorizations are unverified. Do not publish private evidence.
- **Rollback:** remove this offline review aid or resume from draft #181. No deployment, infrastructure cost or migration.

From runtime/phase04:

```sh
python -m experiments.phase07_visual.review_preflight experiments/phase07_visual/review_preflight.synthetic.v1.json
python -m unittest discover -s tests -p test_review_preflight.py -v
```

The supplied synthetic sample must return HOLD. When reusing this workflow, validate the destination's protocol; do not reuse ABC receipts or inputs.
