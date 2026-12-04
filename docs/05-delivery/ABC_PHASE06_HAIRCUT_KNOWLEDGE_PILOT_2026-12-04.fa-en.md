# ABC فاز ۶ | پایلوت آفلاین مشاورهٔ کوتاهی مردانه

محدوده: مشاورهٔ حضوریِ کوتاهی موی مردانهٔ غیرشیمیایی، فقط با سناریوی ساختگی. این بسته نه پیشنهاد کوتاهی می‌دهد، نه عکس یا اطلاعات مشتری می‌گیرد و نه اجازهٔ خدمت صادر می‌کند. نسخهٔ تعاملی موجود در [فاز ۵](../../runtime/phase04/experiments/phase05_profiles/abc-haircut-pilot.fa.html) رسید ساختگی می‌سازد؛ فاز ۶ همان رسید را دوباره اجرا می‌کند و مشخص می‌کند چه بخش‌هایی منبع کاندید دارند و کدام بخش‌ها پشتوانهٔ تأییدشده ندارند.

## آنچه به منبع وصل شده است

| کاندید | جای دقیق | برداشت محدود برای بازبینی |
| --- | --- | --- |
| [Skills England: OCC1273](https://occupational-maps.skillsengland.education.gov.uk/maps/occupation/OCC1273)، مرتبط با [ST1273 v1.0](https://skillsengland.education.gov.uk/apprenticeships/st1273-v1-0) | S13 | مشاهدهٔ مستقیم توسط فرد حرفه‌ای بخشی از مشاوره است. این ارجاع پاسخ‌های فرم، تصمیم ایمنی، یا صلاحیت فرد را تأیید نمی‌کند. |
| [Australian National Training Register: SHBHCUT007](https://training.gov.au/assets/SHB/SHBHCUT007_R1.pdf)، Release 1 | صفحهٔ ۳، بندهای ۱٫۲–۱٫۳ | گفت‌وگو دربارهٔ نتیجهٔ مدنظر و نگهداری روزمره به محدودهٔ مشاوره مربوط است. تصویر، دستور کوتاهی و توصیه وارد پایلوت نشده‌اند. |

هیچ‌یک معیار قانونی یا مجوز فعالیت محل اجرا محسوب نمی‌شوند. سند انگلیسی و استرالیایی به‌عنوان متن در مخزن یا محصول توزیع نشده‌اند. پاورقی و شرایط سایت انگلیسی دربارهٔ مجوز عمومی با استثناهاست؛ PDF استرالیایی اعلامیهٔ حق نشر دارد. هر دو **صرفاً مرجع** هستند؛ حق استفادهٔ عملیاتی و تأیید متخصص ثبت نشده‌است. گزینه‌های گذار و حالت لبه پشتوانهٔ معتبر در این بسته ندارند. سؤال ایمنی بی‌پاسخ، نامطمئن یا دارای نگرانی، رسید کامل تولید نمی‌کند.

## Reproduce

From `runtime/phase04` (Python standard library; no server or API):

```sh
python -m experiments.phase06_review.evidence_readiness --demo --knowledge
python -m experiments.phase06_review.evidence_readiness receipt.json --knowledge
python -m experiments.phase06_review.evidence_readiness --demo --snapshots /path/to/captures
PYTHONPATH=.:tests python -m unittest -v test_phase06_haircut_knowledge test_phase06_evidence_readiness
```

For the optional last audit input, obtain the source bytes separately under
their own terms and place them in the capture directory as `st1273.html`
and `shbhcut007.pdf` (see the [catalog](../../runtime/phase04/experiments/phase06_review/haircut_knowledge.json)).
The audit makes no network requests and distinguishes absent, inaccessible,
oversized and non-matching captures. A changed web rendering is expected
to mismatch if it changes any bytes: retain it separately and review it
as a new version, rather than changing the pin to make a run pass.
The date and digest pin a specific capture, not a publisher signature.
An exact byte match does not establish accuracy, applicability, consent,
copyright permission, independent approval or verified observations.

Exit 3 means the synthetic replay produced a blocked report regardless
of source match; exit 2 means invalid input or catalog/profile binding and
no report. No successful authorization exit exists. The legacy invocation
without `--knowledge` or `--snapshots` retains its existing output contract.

## Remaining acceptance

A real qualified specialist must verify the intake questions and safety
stops on the exact profile, a rights holder or authorized reviewer must
resolve intended use of versions cited, and independent acceptance must
be recorded before proposing any customer-facing rollout. Private deployment
is a separate approval. This change does not close either phase.
