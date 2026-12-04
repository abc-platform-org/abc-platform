# ABC فاز ۵ | ۷۲ سناریوی آفلاین و پروندهٔ پایلوت

پیشنهاد برای اولین پایلوت واقعی: **مشاورهٔ کوتاهی مردانهٔ غیرشیمیایی**،
در سالن و با حضور متخصص. این خدمت در جدول پوشش محصول نامزد MVP است
و مثال سؤال‌های آن از قبل در معماری محصول مشخص شده. دامنهٔ پیشنهادی
فقط مشاوره است: بدون عکس مشتری، رنگ و مواد، تجویز یا اجرای خودکار.

این انتخاب، پیشنهاد برای بازبینی است، نه فعال‌سازی خدمت یا تأیید فاز.
مدارک لازم برای متخصص پایین آمده‌اند. پس از تأیید متخصص، فهرست سؤال‌ها
و موارد توقف باید روی همان نسخه ثبت و دوباره در جریان هدف اجرا شوند.

## PQ-06: six scenario archetypes, each with 12 cases

| Archetype | Specific preference under review | Scope |
| --- | --- | --- |
| Men's haircut | Transition and edge, conditional on stated direction | Proposed initial non-chemical consultation pilot; not approved |
| Haircut and styling | Styling budget, look direction and optional fringe | Synthetic only |
| Beard and grooming | Care routine, shape and optional line preference | Synthetic only |
| Hair color | Upkeep, tone and optional contrast | Visual-proof fixture only; not chemical service |
| Makeup and bridal | Occasion, finish and optional intensity | Synthetic only |
| Nails | Hand use, design and optional shape | Synthetic only |

The [product specification](../01-product/phase-01/ADAPTIVE_CONSULTATION_SPEC.md)
sets a minimum of six archetypes (PQ‑06), followed by per-family specialist
review. The [coverage table](../01-product/phase-01/SERVICE_PACK_COVERAGE.csv)
marks these packs unreleased. The matrix here is a separate server-free
development witness. It does not register or route a released service in
ENG‑02, reuse answers across service scopes, or treat a structured
`SPECIALIST_RECORDED` fixture as verified human identity or professional clearance.

### Executed evidence and reproduction

The development run returned **72/72**: 36 question selections, 18 specialist
holds, 6 contradiction holds and 12 completed review inputs. Negative cases
cover wrong service scope, rejected inferred evidence, explicit unknowns and
conflicts. Each profile checks suppression of already-known or inapplicable
questions, and all 72 cases require no recommended action or release.

From the repository's `runtime/phase04` directory:

```sh
python -m experiments.phase05_profiles.run_golden > /tmp/abc-pq06.json
cmp /tmp/abc-pq06.json experiments/phase05_profiles/golden_receipt.json
PYTHONPATH=. python -m unittest discover -s tests -p test_phase05_golden_profile_review.py -v
```

Version `2026-12-04.a1`; the SHA‑256 of the profile file is recorded in the
[deterministic receipt](../../runtime/phase04/experiments/phase05_profiles/golden_receipt.json).
The other Phase 05 behavior and mobile-size Chromium evidence remain in the
[conflict acceptance report](ABC_PHASE05_CONFLICT_REVIEW_AND_ACCEPTANCE_2026-12-04.fa-en.md).

### What an actual pilot reviewer must approve

1. Named qualified haircut specialist (role/qualification reference kept
   privately), approved in-salon and non-chemical consultation scope.
2. Exact question IDs, choice values, mandatory vs optional designation,
   what a specialist must observe, and which missing or conflicting inputs
   trigger a stop. Verify that no language implies clinical clearance.
3. Actual browser/shared-screen flow: review minimum questions per input,
   fresh/saved session, two inconsistent answers, forbidden override,
   authenticated visibility and mobile/device accessibility. Capture cases,
   observed outcomes and limits without collecting real client data.
4. Exact profile hash/commit, decision and separate reviewer. Record
   `APPROVE / CHANGES_REQUESTED / REJECT` with evidence privately. Validate
   the target service flow and the separately open Phase 04 dependency before
   asserting formal Phase 05 closure.

No verified expert decision recorded. No app production migration, provider,
paid API, runtime registration, release gate or branch-main change.
