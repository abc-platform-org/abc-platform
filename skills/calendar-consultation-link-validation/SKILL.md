---
name: calendar-consultation-link-validation
description: Validate the local ABC appointment-to-consultation link without granting consent or changing the frozen contract.
---

# Appointment-to-consultation regression

Asset ABC-SK-CONSULT-01, v1.0. Owner: ABC engineering. Review: independent reviewer not assigned. Recovery baseline: PR 171 (f1884f43).

1. Use only the disposable Phase 04 PostgreSQL bootstrap. Set the same synthetic DSNs as foundation CI. Set ABC_CALENDAR_BROWSER to a usable Chromium executable. From runtime/phase04, include the tests directory on PYTHONPATH and run python -m unittest -v test_appointment_consultation.
2. In the synthetic salon, book as reception. As the assigned specialist with the signed test identity, open the exact branch/day appointment from the calendar, prepare it, drop the successful response and then reload and repeat. Confirm one session, one event, one audit receipt and no consent.
3. Confirm the response satisfies the frozen session schema and binds the canonical booking. Verify tenant, branch, specialist and issuer separation, replay after revocation/cancellation, and wrong client or service denial. A valid session must not unblock media or bypass managed workload policy.
4. Record base/head, local DB and browser versions and observed counts. Do not use real identities, real photos, managed infrastructure or production data. Stop on mismatch or audit/consent side effects. Recreate the isolated database from the baseline to roll back.
