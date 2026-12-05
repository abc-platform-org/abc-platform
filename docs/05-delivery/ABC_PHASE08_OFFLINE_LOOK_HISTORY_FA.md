<div dir="rtl" align="right" lang="fa">

# تاریخچهٔ آزمایشی نسخه‌های ظاهر

**شناسه:** `ABC-L08-01/OFFLINE-01` · **دستورالعمل:** `ABC-OPS-001 v1.0` · **تاریخ:** ۵ دسامبر ۲۰۲۶

**مسئول:** مهندسی ABC. **بازبین مستقل:** تعیین نشده. **نقطهٔ بازیابی:** [کامیت تمرین یکپارچهٔ تصویر](https://github.com/abc-platform-org/abc-platform/commit/3d4d4c575cace4b06f400380775c56be7da7e567). بازگشت با کنارگذاشتن این شاخه؛ هیچ استقراری انجام نشد.

طبق [طراحی تاریخچه](../03-ai-studio/LOOK_VERSIONING.md) و [مرز موتور ۱۲](../02-architecture/engines/ENG-12.md)، یک تاریخچهٔ آفلاین به پیش‌نمایش‌های خصوصی و ساختگی فاز ۷ متصل شد:

- هر نسخه به والد، شناسهٔ تصویر اصلی ثابت و هش پیش‌نمایش متصل است. مقایسه فقط میان نسخه‌های دارای اصل مشترک انجام می‌شود.
- بازگشت، نسخه‌های قبلی را حذف یا بازنویسی نمی‌کند؛ کار بعدی از همان نقطه یک شاخهٔ تازه می‌سازد. شمارهٔ تغییر وضعیت همیشه جلو می‌رود؛ بنابراین خروجی دیررس حتی پس از بازگشت به نسخهٔ قبلی نمی‌تواند جای نسخهٔ فعال را بگیرد.
- پس از قفل‌کردن نسخهٔ منتخب، افزودن و بازگشت مسدود می‌شوند. قفل انتخاب، مجوز عرضه یا اجرای خدمت نیست. با لغو رضایت، خواندن تاریخچه و مقایسه هم متوقف می‌شوند. پیش‌نمایشِ نشست دیگر یا تکراری وارد تاریخچه نمی‌شود.

**شاهد:** ۱۰۱ آزمون محلی موفق، از جمله ۶ آزمون تازه. این تمرین منطق ثبت نسخه و کنترل وضعیت را می‌سنجد؛ دو پیش‌نمایش می‌توانند محتوای یکسان داشته باشند و هیچ ادعایی دربارهٔ دقت اصلاح ناحیه/ویژگی، پایداری روی دیسک، رقابت چند پردازشگر، رابط کاربری یا انتشار محصول نشده است. گیت‌های فازهای ۶ و ۷ برای مشتری همچنان بازند.

</div>

## Reproduce

From `runtime/phase04`:

```sh
PYTHONPATH=.:tests python3 -m unittest test_phase08_look_history test_phase07_visual_fixture_flow \
  test_phase07_hairline_proxies test_phase07_soft_edge test_phase07_locked_pixels \
  test_phase07_fixture_intake test_eng04_visual_qa_real_pixels test_eng04_scoped_real_visual \
  test_phase06_offline_decision_trace test_phase06_tehran_dry_run \
  test_phase06_uk_reference_drift test_phase06_specialist_review_intake \
  test_phase06_haircut_knowledge test_phase06_evidence_readiness
```
