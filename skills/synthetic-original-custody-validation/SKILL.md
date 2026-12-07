---
name: synthetic-original-custody-validation
description: Verify immutable synthetic original custody, replacement, restart and consent revocation in ABC.
---

# Synthetic original custody verification

Asset ABC-SK-ORIGINAL-01 v1.0. Owner: ABC engineering. Independent acceptance remains open. Recovery: PR 175 (57537d3d).

1. Use only the IPv4 loopback, disposable Phase 04 CI database. Bootstrap managed test dependencies plus isolated salon migrations. Set ABC_CALENDAR_BROWSER to Chromium and include tests on PYTHONPATH. From runtime/phase04 run python -m unittest -v test_synthetic_original_custody test_synthetic_capture_quality test_canonical_consent_preview.
2. With the separate synthetic customer and verifier identities, approve both purposes. The specialist registers the first built-in reference; lose the response and repeat the same request. Reopen the same consultation and compare asset ID, version and hash. Replace it with the second built-in reference. Confirm one new version and byte-for-byte equality of the prior original.
3. Try low-quality, another consultation, a substituted pixel buffer, and a different identity. All must fail before an original is exposed or recorded. Check an in-flight row-lock wait as revocation commits, then verify denied read and pre-handoff. Regrant must not re-expose the old original.
4. No actual media or execution capability may be returned. Assert the worker never serves raw bytes and the protected original role cannot be assumed. Stop on any unexpected access or mutation. Roll back by disabling the optional harness and discarding the disposable database.
