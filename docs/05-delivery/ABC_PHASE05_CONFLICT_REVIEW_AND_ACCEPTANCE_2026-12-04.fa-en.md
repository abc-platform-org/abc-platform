# ABC فاز ۰۵ | بازبینی تعارض و پروندهٔ پذیرش

**نتیجه: مسیر آزمایشی آمادهٔ بازبینی است، فاز رسماً بسته نیست.** اگر
یک پاسخ جدید با پاسخ ثبت‌شده متفاوت باشد، متخصص آزمایشی می‌تواند تعارض
را گزارش کند. هر دو مقدار جداگانه حفظ می‌شوند و موتور تا رسیدگی، سؤال
بعدی یا وضعیت آمادهٔ توصیه نمی‌دهد. صفحه پس از تازه‌سازی هم وضعیت را
از دیتابیس می‌خواند. تعارض سؤال ایمنی یا هدفی که هنوز معلوم نیست در
این نمونه قابل رفع نیست. برای تعارضِ صرفاً ترجیحی، متخصص آزمایشی می‌تواند
پس از بررسی، یکی از دو پاسخ را برای ادامه انتخاب کند؛ پاسخ ثبت‌شدهٔ
اولیه تغییر نمی‌کند.

## Engineering and evidence

- The [Phase 05 roadmap](MASTER_ROADMAP_16_PHASES.md#phase-05--adaptive-consultation-engine)
  and [consultation specification](../01-product/phase-01/ADAPTIVE_CONSULTATION_SPEC.md)
  govern this review. Built on [#118](https://github.com/abc-platform-org/abc-platform/pull/118)
  and [#119](https://github.com/abc-platform-org/abc-platform/pull/119).
- Separate loopback-only report and resolve endpoints use the verified
  assigned **synthetic** specialist and a same-transaction scope/version
  check. The user supplies bounded, canonical choice values, never narrative.
  Conflict, resolution, and idempotency records remain distinct from
  original answers. Concurrent matching copies create one record. One
  case per answer in the fixture; a new conflict on an already reviewed
  answer is not accepted by this preview.
- The app disables next-question advancement while disagreement is open,
  including the prior goal-clarification path. ENG-14 restricts local
  resolution to preference-only cases with known critical answers and
  sensitivity NO. A blocked safety answer cannot be overwritten or
  approved here. No clinical/workflow release or downstream evaluation
  is performed.
- Reproduction from `runtime/phase04` on Python 3.12:

```sh
python -m pip install -r requirements.txt playwright==1.56.0
python -m playwright install chromium
ABC_ENV=LOCAL_INTEGRATION_ONLY PYTHONPATH=.:tests python -m unittest -v \
  test_eng02_answer_conflicts test_eng02_consultation \
  test_eng02_eng06_five_process_chain test_ai_studio_v2_offline
ABC_ENV=LOCAL_INTEGRATION_ONLY python -m studio_preview.verify_browser
```

## Gate disposition

| Work or evidence | Result |
| --- | --- |
| Bounded question catalog and normalized choice codes | Demonstrated for one fictional hair profile. No validated natural-language intake or real service profile. |
| Value-ranked questioning and stop rules | Verified offline: critical-first ordering; 27 golden combinations, no duplicate or irrelevant follow-up in those cases; unknown-critical and unclear-goal stops. |
| Contradictions and specialist override | Verified offline: durable critical hold and separate specialist preference selection. No capability to clear a real safety dispute. |
| Console/mobile-size UX and replay | Loopback Chromium: five scenarios, including case status after refresh, deliberate response loss, one audited replay, and denied direct writes. Physical iPhone/Safari and professional usability still untested. |
| Exact source and contracts | Stacked draft review; no change to frozen v1, managed PostgreSQL, or the release ledger. Merge and independent acceptance not implied. |
| Expert service validation and final acceptance | **Open**: select actual pilot service scope and appoint qualified specialist; approve required/optional variables, permitted answer codes, safety stops and authority to resolve cases on the exact profile version. Execute approved fictional cases in the target workflow, retain signed decision and obtain independent review of the exact code/artefacts before marking the gate PASS. |
| Phase 04 dependency | **Still open**: Phase 04 private staging remains deferred. Do not substitute paid providers, public staging or real customer traffic. |

### Specialist record to complete

Record the reviewer identity and qualification reference, service and exact
profile/commit, approved question and choice IDs, escalation triggers, which
roles may resolve which cases, tested-case links, residual risks, disposition
and date. Do not enter customer notes, secrets or simulated signatures into
the public repository. No signoff has been asserted or sent on the user's behalf.
