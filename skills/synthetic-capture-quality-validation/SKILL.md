---
name: synthetic-capture-quality-validation
description: Verify ABC's fixed calibration-card retake path following canonical synthetic consultation consent.
---

# Validate the synthetic capture-quality handoff

Asset ABC-SK-CAPTURE-QUALITY-01 v1.0. Owner: ABC engineering. Independent review remains unassigned. Recovery: PR 174, 2af69986.

1. In the disposable foundation setup only, set ABC_CALENDAR_BROWSER and the CI loopback PostgreSQL DSNs. Bootstrap the exact checkout; from runtime/phase04 include the tests directory on PYTHONPATH and run python -m unittest -v test_synthetic_capture_quality test_canonical_consent_preview.
2. Enroll a synthetic consultation for the canonical preview. With separate synthetic identities record and review capture and AI permissions. Verify rejection for absent/single-purpose evidence, different user and different session. Legacy consent must not admit the fixture tool.
3. From the specialist browser, choose Soft focus, verify retake and its reason, switch to the reference card and verify review-only readiness. Withdraw consent and check from the same page. The separate integration test withdraws between measurement and response and withholds the report.
4. Verify there is no upload or camera control, no external requests, no image persistence, no execution capability, and no new session event or state mutation. Do not use real photos or customer data. For rollback, run the prior checkout with the isolated preview off.
