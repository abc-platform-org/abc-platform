# ABC فاز ۰۴ | بازگرداندن کنترل‌شده از صف خطا

**این آزمایش محلی است. استقرار محیط خصوصی هنوز مجاز نیست.** این تغییر
آزمایش می‌کند که پس از سه خرابی، فقط همان کارِ تأییدشده و فقط یک‌بار
از صف خطا برای بازبینی دوباره برگردد. اگر رضایت لغو شده باشد، کار
در صف خطا می‌ماند و هیچ رسید یا پیام پایین‌دستی نوشته نمی‌شود.

## Local Issue #82 evidence

This slice builds on [#116](https://github.com/abc-platform-org/abc-platform/pull/116).
It uses the same signed HTTP entry, fictional four-answer path and version 4
checkpoint through the held ENG05 artifact. Each fixture uses PostgreSQL
16.2 and the same existing isolated workers; SQL for the re-drive is
**test-only**, not a migration or deployed administrative endpoint.

- **Exact intent:** handoff, tenant, branch, session, correlation and
  checkpoint must all match. The stored inputs must still match their
  fingerprints, the held downstream edge must remain held, and the current scoped
  fixture consent must authorize the session at execution time.
- **One durable transaction:** record the original three attempts, reason,
  request, fixture DB login and scope as part of moving that same job to a
  fresh retry budget. Three simultaneous matching requests yield precisely
  one change. The fixture worker has no direct audit-table access and cannot
  use the administrative helper.
- **No release:** the existing worker can write at most one hash-bound
  `BLOCKED_PROFESSIONAL_SOURCE` receipt. No stale claim can ACK, and no
  downstream inbox delivery is created. Withdrawal before re-drive fails
  with no audit receipt; if the re-driven job crashes three more times,
  a different request cannot extend the budget again.

Run the updated strict [fixture command](ABC_PHASE04_ISSUE82_SIGNED_ENTRY_CRASH_RECOVERY_2026-12-04.fa-en.md#reproduce)
on a fresh, dedicated local database to execute nine scenarios without skip
credits. The fixture table is removed at teardown. The `postgres` test
login is intentionally not evidence of a production operator, approval,
ACL, immutable external audit, or actual operator privilege design.

## Private staging handoff: HOLD, not run

| Required before private work resumes | Where to record or verify |
| --- | --- |
| Approve the exact private compute and external PostgreSQL 16+ providers and plan IDs, region, numeric month-one/recurring caps and currency, billing owner, named operator and rollback owner. | [#63: owner hold and decision](https://github.com/abc-platform-org/abc-platform/issues/63) |
| Confirm the independently reviewed private topology, managed issuer/vault and PostgreSQL server/client certificate validation. Keep auto-deploy disabled; synthetic data only. Do not substitute a public/free workaround. | [#84: Security](https://github.com/abc-platform-org/abc-platform/issues/84), [#80: architecture](https://github.com/abc-platform-org/abc-platform/issues/80) |
| Pin the exact deployable revision and artifact digest; record external identities, workload bindings, and per-edge traces. Run the authorized lane plus a supervised rollback, restore, alerts and SLO checks under a named operator. | [#82: workflow](https://github.com/abc-platform-org/abc-platform/issues/82), [#85: SRE](https://github.com/abc-platform-org/abc-platform/issues/85) |

Re-drive evidence only reduces the local #82 gap. No provider resource was
created, no network exposure changed, and no cost, signatures, customer
data, positive professional decision, managed run, ENG07 or production
release is implied. Do not close the phase or the private staging hold.
