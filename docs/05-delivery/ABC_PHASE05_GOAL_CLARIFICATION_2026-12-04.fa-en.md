# ABC فاز ۰۵ | ثبت روشن‌شدن هدف و ادامهٔ جلسه

نمونهٔ آفلاین، با دادهٔ ساختگی: وقتی فقط هدف نامشخص باشد، متخصصِ
آزمایشی می‌تواند هدف روشن‌شده و دلیل را ثبت کند. پاسخ اولیه پاک یا
بازنویسی نمی‌شود. برنامه دوباره از سؤال بعدی ادامه می‌دهد. با حساسیت
گزارش‌شده یا دادهٔ ضروری نامعلوم، این مسیر باز نمی‌شود.

## Scope and safeguards

The established [offline consultation](ABC_PHASE05_OFFLINE_ADAPTIVE_CONSULTATION_2026-12-04.fa-en.md)
now provides the separate, loopback-only `POST /_studio/consultations/{id}/goal-clarification`
development operation. The assigned synthetic specialist is resolved by the
existing preview authority, not accepted from the request body. No free text
or customer data is needed. The values `SUBTLE`/`BOLD` and the two bounded
reason codes are the only input options.

Within one SQLite write transaction, admission rechecks scope, assigned
identity, current session state/version and original answer ID. The
clarification-only ENG-14 fixture rule requires both original critical
answers to be known (and sensitivity `NO`), plus the original `UNSURE` goal.
A separate record ties the new value to the original answer, synthetic
actor/issuer, reason, version and decision ID without overwriting history.
The original goal remains `UNSURE` in the answer table. Active scopes can
replay the exact receipt; changed intent or another submission cannot replace
the clarification. The rule never changes a safety answer or authorizes treatment.

### Checked in the development runtime

- Concurrent copies of one intent returned the same receipt and wrote one
  clarification. Invalid reason, wrong origin, stale version, and an attempted
  clarification during a flagged safety stop were rejected.
- In Chromium at 390×844, a deliberately lost response was followed by page
  refresh, same-key replay and exact receipt. The next relevant question
  appeared, the original stored answer stayed unchanged, and the synthetic
  session reached the end of the local questionnaire.
- 34 targeted Python tests with no skips, including the previous golden and
  five-process cases. All three local browser scenarios passed. No physical
  iPhone, Safari, expert signoff, cross-engine reinterpretation or deployed
  PostgreSQL operation was demonstrated.

To reproduce, use the same development commands as the previous offline slice.
No production migration, v1 API schema, provider, release gate, or billable
resource was changed. The next product work is expert approval of real service
profiles and formal end-to-end verification, not replay of the synthetic
permission as a customer entitlement.
