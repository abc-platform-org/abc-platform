<div dir="rtl" align="right" lang="fa">

# کنترل نسخهٔ دستورالعمل و امکانات سالن در تمرین فاز ۹

**شناسه:** `ABC-L09-01/OFFLINE-03` · **دستورالعمل:** `ABC-OPS-001 v1.0` · **تاریخ:** ۶ دسامبر ۲۰۲۶

**مسئول:** مهندسی ABC. **بازبینی حرفه‌ای مستقل:** ثبت نشده است. **مبنا و بازیابی:** [پیوند نشست ساختگی](https://github.com/abc-platform-org/abc-platform/commit/70a8d6c5f6dc1fceb13443cdc222774a4a9f5596). شاخهٔ آزمایشی را برای بازگشت کنار بگذارید؛ هیچ چیزی مستقر نشده است.

طبق [طراحی برنامهٔ تخصصی](../03-ai-studio/TECHNICAL_PLANNING.md)، بازبینی به نشست، رسید مشاوره و نسخهٔ قفل‌شدهٔ ظاهر، نسخهٔ دستورالعمل و فهرست امکانات پیوند داده می‌شود. سه نسخه و سه پیش‌نیاز این تمرین ساختگی‌اند و هیچ دستور اجرای خدمت یا متن تخصصی ندارند. بازهٔ زمانی نسخه از ابتدا شامل و در انتها انحصاری است.

| وضعیت تمرین | نتیجه |
| --- | --- |
| دستورالعمل ثبت نشده، ناشناخته، آینده یا منقضی | مسیر بازبینی متوقف می‌شود. |
| امکانات ثبت‌شده کافی نیستند | نام هر موردِ کمبود در گزارش می‌آید؛ چیزی برای بازبینی آماده نمی‌شود. |
| نسخه و امکانات آزمایشی همخوان‌اند | فقط «آمادهٔ بازبینی آزمایشی»؛ هیچ برنامه یا مجوزی صادر نمی‌شود. |
| نسخهٔ دستورالعمل یا امکانات تغییر کرد، رسید جایگزین شد، تصویر دوباره ثبت شد یا رضایت لغو شد | بازبینی قبلی قابل بازکردن نیست. |

**شاهد:** ۱۲۸ آزمون محلی انتخاب‌شده، شامل ۷ آزمون تازه، پاس شدند. حتی در حالت آزمایشیِ کامل، نبود دستورالعمل واقعیِ مصوب، احراز نشست، شرایط شروع و یافته‌های ایمنی، امکانات واقعی سالن و تأیید متخصص مستقل در گزارش باقی می‌ماند. هیچ قرارداد عمومی، اتصال مشتری، برنامهٔ تخصصی واقعی یا انتشار تغییر نکرد.

</div>

From `runtime/phase04`:

```sh
PYTHONPATH=.:tests python3 -m unittest test_phase09_prerequisite_review \
  test_phase09_bound_session_review test_phase09_plan_preflight test_phase08_selective_refinement \
  test_phase08_look_history test_phase07_visual_fixture_flow test_phase07_hairline_proxies \
  test_phase07_soft_edge test_phase07_locked_pixels test_phase07_fixture_intake \
  test_eng04_visual_qa_real_pixels test_eng04_scoped_real_visual test_phase06_offline_decision_trace \
  test_phase06_tehran_dry_run test_phase06_uk_reference_drift test_phase06_specialist_review_intake \
  test_phase06_haircut_knowledge test_phase06_evidence_readiness
```
