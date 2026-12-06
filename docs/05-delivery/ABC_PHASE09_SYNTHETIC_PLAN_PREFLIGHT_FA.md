<div dir="rtl" align="right" lang="fa">

# کنترل پیش‌نیازهای برنامهٔ تخصصی پس از انتخاب ظاهر

**شناسه:** `ABC-L09-01/OFFLINE-01` · **دستورالعمل:** `ABC-OPS-001 v1.0` · **تاریخ:** ۶ دسامبر ۲۰۲۶

**مسئول:** مهندسی ABC. **بازبین مستقل:** تعیین نشده. **مبنا و بازیابی:** [شاخهٔ آزمایشی اصلاح محدود](https://github.com/abc-platform-org/abc-platform/commit/28d44bf5f587e46d4d12350571e946c055e84b8b). با کنار گذاشتن شاخه به مبنا برگردید. [پذیرش تمرین مرورگر](https://github.com/abc-platform-org/abc-platform/pull/149) شاهدی جداگانه است و این آزمایش به رابط یا محیط اجرا متصل نیست.

مطابق [طراحی برنامه‌ریزی تخصصی](../03-ai-studio/TECHNICAL_PLANNING.md)، انتخاب ظاهر به‌تنهایی مجوز ساخت برنامهٔ اجرایی نیست. این پیش‌بررسی روی دادهٔ ساختگی، نسخهٔ قفل‌شده و هش پیش‌نمایش را به اثرانگشت رسید و گزارش بازپخش فاز ۶ در یک **گزارش تشخیصی** پیوند می‌دهد. هویت مشترک نشست این دو بسته اثبات نشده و صریحاً به‌عنوان مانع ثبت می‌شود.

- هر شش رسید ساختگی، اثرانگشت تشخیصی متفاوت تولید کردند؛ وضعیت امکان‌سنجی «نامعلوم» ماند و هیچ برنامه، دستورالعمل، مجوز اجرا یا تحویل به سالن صادر نشد.
- نسخهٔ قفل‌نشده یا قدیمی، ثبت مجدد تصویر، لغو رضایت، رسید تغییر‌یافته یا ادعای مجوز در خروجی بالادستی رد شد. رضایت درست پیش از صدور گزارش دوباره بررسی می‌شود.
- موانع ثبت‌شده برای کار واقعی: پیوند معتبر نشست، شرایط شروع و یافته‌های ایمنی، دستورالعمل تخصصی مصوبِ نسخه‌دار، توان اجرایی سالن و تأیید مستقل متخصص. این شاهد، این پیش‌نیازها یا [تسک ۷۹](https://github.com/abc-platform-org/abc-platform/issues/79) را نمی‌بندد.

**نتیجه:** ۱۱۳ آزمون محلی انتخاب‌شده پاس شدند، شامل ۶ آزمون جدید. هیچ قرارداد عمومی، مسیر مشتری، استقرار یا کد موتور عملیاتی تغییر نکرد.

</div>

## Reproduce

From `runtime/phase04`:

```sh
PYTHONPATH=.:tests python3 -m unittest test_phase09_plan_preflight \
  test_phase08_selective_refinement test_phase08_look_history test_phase07_visual_fixture_flow \
  test_phase07_hairline_proxies test_phase07_soft_edge test_phase07_locked_pixels \
  test_phase07_fixture_intake test_eng04_visual_qa_real_pixels test_eng04_scoped_real_visual \
  test_phase06_offline_decision_trace test_phase06_tehran_dry_run test_phase06_uk_reference_drift \
  test_phase06_specialist_review_intake test_phase06_haircut_knowledge test_phase06_evidence_readiness
```
