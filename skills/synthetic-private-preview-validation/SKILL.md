---
name: synthetic-private-preview-validation
description: Verify independent storage consent, immutable source, scoped private derivative, and fail-closed late outputs.
---

# Synthetic preview custody regression

Asset ABC-SK-PRIVATE-PREVIEW-01 v1.0. Owner: ABC engineering. Independent sign-off remains unassigned. Recovery: PR 176, ce215fce.

1. Use only the disposable loopback PostgreSQL 16 database, synthetic credentials and Chromium. Bootstrap the exact commit and run python -m unittest -v test_synthetic_private_preview test_synthetic_original_custody from runtime/phase04 with tests on PYTHONPATH.
2. With distinct test customer, reviewer and specialist identities, verify absence or pending preview-storage consent denies preparation. Approve the separate purpose and build the visual derivative. Verify its separate ID and digest, exact source asset/version and no changes to original bytes. Repeating the same job must not create another stored derivative.
3. Repeat while swapping the source or withdrawing storage permission between source read and finalize. Neither late result may be committed or shown. Verify the currently visible browser preview clears after withdrawal and cannot be retrieved under renewed consent using its old job.
4. Preserve URL and access boundaries. The enabled local view can serve only the generated preview; no original, camera or storage path may escape. No production policy, real credential, media upload or model call. Disable the fixture and discard the database for rollback.
