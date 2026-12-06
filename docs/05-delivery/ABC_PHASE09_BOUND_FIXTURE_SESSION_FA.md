<div dir="rtl" align="right" lang="fa">

# پیوند رسید مشاوره با انتخاب قفل‌شدهٔ همان نشست آزمایشی

**شناسه:** `ABC-L09-01/OFFLINE-02` · **دستورالعمل:** `ABC-OPS-001 v1.0` · **تاریخ:** ۶ دسامبر ۲۰۲۶

**مسئول:** مهندسی ABC. **بازبین مستقل:** تعیین نشده. **بازیابی:** [کامیت پیش‌بررسی برنامهٔ تخصصی](https://github.com/abc-platform-org/abc-platform/commit/56e601d550b89daa7770e6efae0e3df574edfd14). فقط کد و آزمون تمرین محلی تغییر کردند؛ با کنارگذاشتن شاخه به مبنا برگردید.

رسید فقط از پاسخ‌های ساختگی ثبت‌شده در همان مسیر تمرین ساخته می‌شود؛ رسید آمادهٔ بیرونی وارد این مسیر نمی‌شود. برای هر مرور، رسید جاری و نسخهٔ قفل‌شدهٔ همان تاریخچه دوباره بررسی می‌شوند. شناسه‌های موقت در حافظه‌اند و وارد گزارش نمی‌شوند؛ اثرانگشت رسید، نسخه و پیش‌نمایش برای ردیابی در گزارش می‌ماند.

- در حالت منطبق، نتیجه فقط **آمادهٔ بازبینی آزمایشی** است. وضعیت امکان اجرا همچنان نامعلوم و نیاز به احراز نشست واقعی صریح است. هیچ برنامه، دستورالعمل، تأیید متخصص یا مجوز تحویل به سالن تولید نمی‌شود.
- رسید یا کلید بازبینی نشست دیگر رد می‌شود. نسخهٔ انتخاب‌شدهٔ نشست دیگر حتی با شمارهٔ نسخه و شمارهٔ تغییر یکسان رد می‌شود.
- نسخهٔ قدیمی یا قفل‌نشده، ثبت مجدد تصویر و لغو رضایت مانع بازبینی می‌شوند. جایگزینی رسید، کلید بازبینی قبلی را بی‌اعتبار می‌کند.

**شاهد:** ۱۲۱ آزمون محلی، شامل ۸ آزمون تازه، پاس شدند. پیوند درون‌حافظه‌ای شبیه‌سازی، هویت، رضایت یا هم‌نشستی واقعی را اثبات نمی‌کند. گیت متخصص و منبع مصوب، قابلیت سالن، مجوز اجرای خدمت و [تسک ۷۹](https://github.com/abc-platform-org/abc-platform/issues/79) بازند.

</div>

From `runtime/phase04`:

```sh
PYTHONPATH=.:tests python3 -m unittest test_phase09_bound_session_review \
  test_phase09_plan_preflight test_phase08_selective_refinement test_phase08_look_history \
  test_phase07_visual_fixture_flow test_phase07_hairline_proxies test_phase07_soft_edge \
  test_phase07_locked_pixels test_phase07_fixture_intake test_eng04_visual_qa_real_pixels \
  test_eng04_scoped_real_visual test_phase06_offline_decision_trace test_phase06_tehran_dry_run \
  test_phase06_uk_reference_drift test_phase06_specialist_review_intake \
  test_phase06_haircut_knowledge test_phase06_evidence_readiness
```
