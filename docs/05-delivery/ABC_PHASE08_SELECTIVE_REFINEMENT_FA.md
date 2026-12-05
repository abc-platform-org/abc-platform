<div dir="rtl" align="right" lang="fa">

# اصلاح محدود یک ویژگی در یک ناحیه، بدون بازنویسی اصلاح قبلی

**شناسه:** `ABC-L08-01/OFFLINE-02` · **دستورالعمل:** `ABC-OPS-001 v1.0` · **تاریخ:** ۵ دسامبر ۲۰۲۶

**مسئول:** مهندسی ABC. **بازبین مستقل:** تعیین نشده. **مبنا و نقطهٔ بازیابی:** [کامیت تاریخچهٔ ظاهر](https://github.com/abc-platform-org/abc-platform/commit/bc0a494cd1463bded556108c1de6f798fbc8efcf). این تغییر صرفاً مسیر ساختگی را اضافه می‌کند؛ استقراری وجود ندارد و کنارگذاشتن شاخه کافی است.

طبق [طراحی تاریخچهٔ نسخه](../03-ai-studio/LOOK_VERSIONING.md) و [قاعدهٔ حفظ اصلاحات پذیرفته‌شده](../03-ai-studio/VISUAL_PIPELINE.md)، فقط یک تغییر مشخص در یک ناحیهٔ نام‌دار پذیرفته می‌شود. برای آزمون دو قطعهٔ جداگانه روی نمونهٔ ساخته‌شده در کد تعریف شد. ابتدا کانال قرمز قطعهٔ چپ تغییر کرد؛ سپس کانال قرمز قطعهٔ راست بر اساس **نسخهٔ والدِ اصلاح‌شده** تغییر کرد. اختلاف همهٔ پیکسل‌ها و کانال‌ها با مقادیر مورد انتظار سنجیده شد.

- تغییر دوم، اصلاح قطعهٔ چپ، دیگر کانال‌های رنگ، پیکسل‌های قفل‌شده و نسخهٔ اصلی را دست‌نخورده گذاشت. نسخهٔ تازه فقط مشخصات همان تغییر را در تاریخچه ثبت کرد.
- بازگشت به اصل و تغییر قطعهٔ راست، شاخهٔ جداگانه ساخت و نتیجهٔ قبلی را نگه داشت.
- تغییر عمدی یک کانال دیگر درون محدوده یا یک پیکسل محافظت‌شده، ساخت نسخه را متوقف کرد. ناحیه یا ویژگی پشتیبانی‌نشده، خروجی دیررس، نسخهٔ قفل‌شده و لغو رضایت حین محاسبه نیز رد شدند.

**شاهد:** ۱۰۷ آزمون محلی موفق شدند، شامل ۶ آزمون تازه. فقط عملیات قطعیِ رنگ آزمایشی روی شبکهٔ مصنوعی آزموده شد؛ این کار ناحیه‌یابی خودکار، اصلاح شکل مو، مدل تصویری، همکاری چند پردازشگر یا کیفیت عکس واقعی را اثبات نمی‌کند. هیچ مسیر انتشار یا پردازش مشتری فعال نشده است.

</div>

## Reproduce

From `runtime/phase04`:

```sh
PYTHONPATH=.:tests python3 -m unittest test_phase08_selective_refinement test_phase08_look_history \
  test_phase07_visual_fixture_flow test_phase07_hairline_proxies test_phase07_soft_edge \
  test_phase07_locked_pixels test_phase07_fixture_intake test_eng04_visual_qa_real_pixels \
  test_eng04_scoped_real_visual test_phase06_offline_decision_trace test_phase06_tehran_dry_run \
  test_phase06_uk_reference_drift test_phase06_specialist_review_intake \
  test_phase06_haircut_knowledge test_phase06_evidence_readiness
```
