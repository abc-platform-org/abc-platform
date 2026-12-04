# ABC فاز ۰۵ | مشاورهٔ تطبیقی بدون سرور

**نمونهٔ آفلاین، نه مسیر مشتری واقعی.** موتور ENG‑02 سؤال‌های ضروری را
پیش از ترجیحات می‌پرسد. اگر پاسخ ضروری نامعلوم باشد یا حساسیت گزارش شود،
مسیر متوقف می‌شود. اگر هدف هنوز مشخص نیست، سؤال غیرضروری دربارهٔ میزان
رسیدگی پرسیده نمی‌شود و پیش‌نمایش می‌گوید ابتدا هدف با متخصص روشن شود.
این وضعیت پس از تازه‌سازی صفحه باقی می‌ماند و درخواست مستقیم برای ثبت
پاسخ خارج از ترتیب هم رد می‌شود.

## Engineering slice

The Phase 05 exit criterion in the [roadmap](MASTER_ROADMAP_16_PHASES.md)
requires non-duplicate, relevant questions and no critical-data bypass.
This increment implements one offline branch of the existing fictional hair
consultation. It prioritizes critical questions independently of numeric
preference ranks, rejects missing or downgraded fixture safety fields, and
uses the same decision logic for read, transactional write and snapshot.
The snapshot derives answer IDs and readiness from the same answer set.

An unclear goal stops without recommending or asking maintenance questions.
The browser distinguishes clarification from both completed consultation
and an unknown/flagged safety check. A specialist-labelled write does not
override the stop. Exact authorized replay preserves its original receipt.

### Executed on Linux

- 32 targeted Python tests with no skips, including a 27-case golden matrix,
  the five-process synthetic chain, and the existing offline UI contract.
- Three browser scenarios on Chromium 141: session recovery and denial,
  question flow with replay and safety, and unclear-goal branch at a
  390×844 CSS viewport including refresh and direct write denial. This is
  not a physical iPhone, Safari, or VoiceOver result.
- Phase 04 readiness and frozen v1 operation validators passed without
  changing any gate state.

From `runtime/phase04`, after installing `requirements.txt`:

```sh
ABC_ENV=LOCAL_INTEGRATION_ONLY PYTHONPATH=.:tests python -m unittest -v \
  test_eng02_consultation test_eng02_eng06_five_process_chain test_ai_studio_v2_offline
python -m pip install playwright==1.56.0
python -m playwright install chromium
ABC_ENV=LOCAL_INTEGRATION_ONLY python -m studio_preview.verify_browser
```

No external server, API charge, real customer, photo, or model call is needed.
No contract, managed service, active PostgreSQL consultation write path,
routing, or policy for real clients was changed. Consultant workflow for
resolving a blocked answer, validated variables per released service,
independent acceptance, and Phase 04's private staging remain open.
