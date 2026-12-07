---
name: canonical-consent-preview-validation
description: Test ABC's canonical consent preflight with separate synthetic purpose receipts without getting capture or AI execution authority.
---

# Validate canonical synthetic consent

Asset ABC-SK-CONSENT-02 v1.0. Owner: ABC engineering. Independent product approval remains open. Recovery: PR 173, b144b3b1.

1. Use only the disposable Phase 04 CI database, provisioned with the repository's synthetic PostgreSQL bootstrap. Set ABC_CALENDAR_BROWSER to headless Chromium. From runtime/phase04 with tests on PYTHONPATH, run python -m unittest -v test_canonical_consent_preview test_synthetic_consent_lab test_eng02_capture_pg_gate test_pg_store.
2. In Chromium, use different signed test identities for customer, verifier and specialist. Move pending capture to approved, then separately approve AI. Check the existing consultation media route (send only an empty test request): both approved reach the not-implemented boundary; pending or single-purpose returns a denial. Withdraw one purpose while the specialist's page remains open; the next request must deny immediately.
3. Verify canonical ledger, including a transactional rollback on legacy collision, and the same booked customer cannot reuse a receipt across sessions. Check a disabled binding and elapsed validity. Never accept media bytes, write a real artifact or run a production engine. Check session and outbox remain unchanged.
4. On any rights crossover or write side effect, stop. Disable the laboratory and rebuild the disposable database from the recovery point. Do not modify deployment workflows or apply the candidate migration in a managed database.
