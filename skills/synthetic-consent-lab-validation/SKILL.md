---
name: synthetic-consent-lab-validation
description: Reproduce the independent ABC synthetic consent acceptance gate in local Chromium and disposable PostgreSQL.
---

# Validate synthetic consent

Asset ABC-SK-CONSENT-01 v1.0. Owner: ABC engineering. Independent product approval remains open. Recovery: draft PR 172, commit 48cf3092.

1. Connect only the disposable IPv4 loopback ABC Phase 04 CI database. Bootstrap PostgreSQL with runtime/phase04/tests/bootstrap_postgres.py, the synthetic CI DSNs and ABC_ENV=LOCAL_INTEGRATION_ONLY. No real identities, photos, third-party endpoints or production secrets.
2. Set ABC_CALENDAR_BROWSER to Chromium and add tests to PYTHONPATH. From runtime/phase04 run: python -m unittest -v test_synthetic_consent_lab test_appointment_consultation.
3. The fixture books real database records with synthetic data, starts two distinct sessions for the same customer and issues three independently scoped test credentials. In Chromium, record capture, check pending denial, review as the separate test verifier, check that AI processing and the other session remain denied, then grant AI independently. Withdraw capture and retry from the same open specialist page. Capture must immediately be denied; AI remains verified only on its own evidence, with execution always false.
4. Verify rejection, expiry, tamper rejection, idempotency, issuer and membership scope, and that the canonical consent ledger is empty for the fixture and real media routes stay denied.
5. Record commit, database/browser version and test output. Stop on any permission crossover, side effect or inconsistent duplicate receipt. Discard the disposable database for recovery; never add these tables to managed migrations.
