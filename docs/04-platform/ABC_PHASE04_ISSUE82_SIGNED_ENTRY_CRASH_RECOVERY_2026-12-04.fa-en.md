# ABC فاز ۰۴ | از ساخت جلسه تا بازیابی نتیجه پس از خرابی

در PostgreSQL موقت، یک جلسهٔ ساختگی با درخواست HTTP امضاشده ساخته شد.
چهار پاسخ از مسیر فعلی وارد دفتر شواهد شدند و همان جلسه تا بازبینی ENG06
رسید. پس از توقف فرایند قبل از ثبت، بین سه فرایند جایگزین فقط یکی رسیدِ
عدم مجوز را ثبت کرد. پس از سه توقف پیاپی، مورد جداگانه به صف خطا رفت و
هیچ نتیجه‌ای برای مشتری یا کار جدیدی برای ENG07 ایجاد نشد.

## Precondition and evidence

Development witness for [Issue #82](https://github.com/abc-platform-org/abc-platform/issues/82),
stacked on [#115](https://github.com/abc-platform-org/abc-platform/pull/115).
The preceding ENG03–ENG06 review test started from a direct store create.
The same review lane now starts at the signed loopback HTTP endpoint. All
credentials, scopes, key pairs, answers and consent records are disposable
fixtures. PostgreSQL 16.2 applied all 34 repository migrations.

| Boundary | Verified in this slice |
| --- | --- |
| Entry into PostgreSQL | RS256 fixture OIDC, real loopback HTTP, tenant/session bound; exact create replay preserves the original response after recovery. |
| ENG02 → ENG03 | Four synthetic answers through the existing writer, answer consumer and ENG03 runner reach persisted evidence for state version 4. ENG02/03 are not claimed as deployed OS services in this slice. |
| ENG03 → ENG04 → ENG05 | The review workers consume persisted provenance in separate processes; ENG04/05 use the existing local mTLS fixtures and exact artifact checks. |
| ENG05 → ENG06 | Delivery remains held; a disposable test administrator seeds one exact artifact only after hash/identity checks. No approved canonical ENG01 edge is inferred. |
| Engine worker exits before ACK | A child obtains the two-second lease, computes the blocked decision, and exits abnormally before writing it. PostgreSQL's own clock expires the lease; no database clock change or manual lease update. |
| Concurrent recovery | Three independent processes race; one commits one hash-verified `BLOCKED_PROFESSIONAL_SOURCE` receipt, two obtain no work. The expired owner cannot ACK; the correlation and state version stay attached to the same session. The API still rejects anonymous read. |
| Retry exhaustion | Three actual process exits leave a `CI_LEASE_EXHAUSTED` DLQ row, no effect receipt, and no automatic re-drive or ENG07 work. This is not evidence of an operator re-drive workflow. |
| Other safe refusals | Withdrawal or a newer session checkpoint after claim prevents the same review write. |

## Reproduce

Use only a fresh disposable local PostgreSQL 16 instance or isolated
container, database `abc_phase04_ci`, never a shared or deployed service.
Use the named role DSNs in the [foundation
workflow](../../.github/workflows/phase04-foundation.yml) as local fixture
references, substituting the same explicitly bound loopback address/port
for every role. The runner exits non-zero on absent setup, forbidden DSNs,
failure or skipped cases. From the repository root:

```sh
python -m pip install -r runtime/phase04/requirements.txt
export ABC_ENV=LOCAL_INTEGRATION_ONLY
# Set the ten ABC_TEST_PG_* fixture DSNs for the disposable cluster.
python runtime/phase04/tests/bootstrap_postgres.py
cd runtime/phase04
PYTHONPATH=. python tests/run_issue82_local.py
```

## Do not close Phase 04 on this evidence

The production runtime, contracts, DB privileges and acceptance ledger are
unchanged. The canonical managed ENG01/ENG14 lane and autonomous ENG05→06
edge have not been enabled. Issue #82 still needs that canonical link and
per-edge evidence, controlled re-drive, and independent acceptance on the
approved private topology. No verified professional source, positive P2,
customer release, deployment, or paid API was used.
