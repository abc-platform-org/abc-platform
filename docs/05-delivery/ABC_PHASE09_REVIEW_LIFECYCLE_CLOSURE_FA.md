<div dir="rtl" align="right" lang="fa">

# تحویل یکپارچهٔ تمرین بازبینی متخصص در فاز ۹

**شناسه:** `ABC-L09-02/OFFLINE-CLOSURE-01` · **دستورالعمل:** `ABC-OPS-001 v1.0` · **تاریخ:** ۶ دسامبر ۲۰۲۶

**مسئول:** مهندسی ABC. **بازبین حرفه‌ای مستقل:** ثبت نشده. **نقطهٔ بازیابی:** [کنترل نسخهٔ دستورالعمل و امکانات ساختگی](https://github.com/abc-platform-org/abc-platform/commit/b189c5584ec1f9ed65eb8d9628bb1033eaba55b3). فقط بستهٔ آزمایشی افزوده شده است؛ استقرار وجود ندارد. برای بازیابی شاخهٔ آزمایشی را کنار بگذارید.

طبق [نقش موتور ۱۶](../02-architecture/engines/ENG-16.md) و [طراحی برنامه‌ریزی تخصصی](../03-ai-studio/TECHNICAL_PLANNING.md)، این بسته مسیر «بررسی پیش‌نیاز ← ارسال پرونده ← تصمیم ← اصلاح یا ابطال» را یک‌جا روی داده و نقش‌های ساختگی می‌آزماید.

| معیار تمرین | نتیجه |
| --- | --- |
| نقش ثبت‌کننده و بازبین جدا باشند | خودتأییدی، نقش ناشناس، نقش پروندهٔ دیگر و شناسهٔ نظر نامعتبر رد شدند. |
| سه تصمیم با دلیل ثبت شوند | تأیید صرفاً آزمایشی، رد و برگشت برای اصلاح آزموده شدند؛ علت‌های نامعتبر پذیرفته نشدند. |
| توقف ایمنی مقدم باشد | وضعیت ایمنی نامعلوم یا متوقف، امکان تأیید آزمایشی ندارد؛ هیچ دستور اجرا تولید نمی‌شود. |
| اصلاح دوباره بازبینی شود | ارسال دوبارهٔ همان ورودی رد شد؛ نسخهٔ اصلاح‌شده از نو بازبینی شد و تاریخچهٔ برگشت قبلی حفظ شد. |
| تغییر یا لغو تأیید قبلی را بی‌اعتبار کند | تغییر رسید، تصویر مبنا، نسخهٔ دستورالعمل، ظرفیت سالن یا وضعیت ایمنی، انقضای دستورالعمل، لغو رضایت و پس‌گرفتن اختیار بازبین پوشش داده شدند. |
| شاهد قابل تکرار باشد | پنج خروجی مرجع و زنجیرهٔ اثرانگشت رخدادها ثبت شدند؛ گزارش‌ها قابل بازتولیدند. |

**نتیجهٔ آزمون:** ۱۴۰ آزمون محلی انتخاب‌شده پاس شدند، شامل ۱۲ آزمون تازه. [شاهد ماشینی](../../governance/abc_phase09_review_lifecycle.v1.review.json) هیچ امضای واقعی یا مجوز اجرا ندارد. این دفترِ درون‌حافظه‌ای جای ثبت عملیاتی، امضای دیجیتال یا تأیید یک انسان مستقل را نمی‌گیرد.

**تصمیم تحویل:** مسیر آزمایشی این بخش بسته شد. پذیرش فاز ۹ برای مشتری واقعی باز است: [تسک ۷۹](https://github.com/abc-platform-org/abc-platform/issues/79)، دستورالعمل مصوب نسخه‌دار، احراز صلاحیت متخصص، شرایط واقعی نشست و سالن، و پذیرش محیط اجرا خارج از این تمرین‌اند. چیزی برای مشتری یا سالن ارسال یا فعال نشد.

</div>

From `runtime/phase04`:

```sh
PYTHONPATH=. python3 -m experiments.phase09_review.rehearse_lifecycle
PYTHONPATH=.:tests python3 -m unittest test_phase09_review_lifecycle \
  test_phase09_prerequisite_review test_phase09_bound_session_review test_phase09_plan_preflight \
  test_phase08_selective_refinement test_phase08_look_history test_phase07_visual_fixture_flow \
  test_phase07_hairline_proxies test_phase07_soft_edge test_phase07_locked_pixels \
  test_phase07_fixture_intake test_eng04_visual_qa_real_pixels test_eng04_scoped_real_visual \
  test_phase06_offline_decision_trace test_phase06_tehran_dry_run test_phase06_uk_reference_drift \
  test_phase06_specialist_review_intake test_phase06_haircut_knowledge test_phase06_evidence_readiness
```
