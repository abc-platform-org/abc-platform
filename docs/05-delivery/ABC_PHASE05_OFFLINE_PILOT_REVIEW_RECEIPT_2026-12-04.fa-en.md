# ABC | رسید آفلاین بازبینی پایلوت کوتاهی

در [پیش‌نمایش فارسی](../../runtime/phase04/experiments/phase05_profiles/abc-haircut-pilot.fa.html)
بعد از تکمیل یک مسیر ساختگیِ بدون توقف، دکمهٔ «دانلود رسید بازبینی
آزمایشی» فعال می‌شود. فایل شامل ترتیب پاسخ‌ها، منشأ فرضی هر پاسخ،
سؤال‌های نامرتبطِ ردشده و شناسهٔ نسخهٔ پروفایل است. با تعارض یا پاسخ
ایمنی نامعلوم، مسیر متوقف می‌شود و خروجی ندارد.

The standalone file builds a small JSON receipt on demand with no HTTP(S)
request and no personal data or claim about a real person. This is an offline
rehearsal of a handoff **for review**, not activation of the Phase 06 analysis
or recommendation runtime. It does not change the product API or dispatch
anything to a downstream engine.

From `runtime/phase04`, verify a downloaded file:

```sh
python -m experiments.phase05_profiles.review_packet /path/to/abc-haircut-synthetic-review.json
```

The command replays every allowed step against the pinned local profile
rather than trusting receipt fields. A wrong source label, changed profile,
out-of-order or irrelevant answer, forged release flag, duplicate JSON key,
or a claimed completion after a safety stop is rejected. The tool caps input
at 8192 bytes. The SHA-256 is a consistency fingerprint, **not** a digital
signature, proof of who produced the file, proof that a person answered
the questions, or approval. Anyone can independently recreate a valid
fictional receipt.

### Evidence

- Only 6 of 85 states can download a receipt. All six verify using the
  local CLI logic; none attests human review, provides a recommendation
  or authorizes release.
- Offline Chromium at a 390×844 viewport downloaded a completed receipt,
  verified its contents, then confirmed the button vanished after a
  contradiction. It stayed hidden on unknown and other safety paths.
  No HTTP(S) traffic was needed. Physical iPhone was not tested.
- The broader Phase 05 development suite passed 50 tests. There is no
  certificate, actual stylist decision, customer session, rollout or
  change to the hold on Phase 04. [Review X](ABC_PHASE05_SIMULATED_REVIEWER_X_2026-12-04.fa-en.md)
  remains explicitly a simulation.
