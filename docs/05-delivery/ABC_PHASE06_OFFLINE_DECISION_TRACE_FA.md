<div dir="rtl" align="right" lang="fa">

# بازپخش مسیر توقف پیش از ساخت مشخصات ظاهر

**شناسه:** `ABC-L06-02/OFFLINE-01` · **دستورالعمل:** `ABC-OPS-001 v1.0` · **تاریخ:** ۵ دسامبر ۲۰۲۶

**مسئول:** مهندسی ABC. **بازبین:** بازبین مستقل معماری و سپس مسئولان پذیرش تخصصی و حقوق استفاده؛ هیچ پذیرشی ثبت نشده است. **مبنا و نقطهٔ بازیابی:** [آخرین تحویل تمرین تهران](https://github.com/abc-platform-org/abc-platform/commit/0f2ec06c729aa720566e14d1cca70af36d4cc3c8). با برگرداندن این بستهٔ آزمون و گزارش به مبنا بازگردید؛ چیزی مستقر نشده است.

## چه چیزی انجام شد؟

شش رسید ساختگی کوتاهی مردانه با پروفایل و فهرست ثابت شواهد بازپخش شدند. خروجی از پنج مرحله عبور گزارش می‌دهد: بازپخش رسید، ثبت مشاهدهٔ ساختگی، نبود دانش مجاز، خودداری از پیشنهاد و اجرا نشدن تحویل به موتور مشخصات ظاهر. این پنج برچسب مرزهای معماری را نشان می‌دهند؛ به معنی اجرای پنج سرویس، پذیرش زیرساخت یا ثبت دادهٔ واقعی نیستند.

برای هر مسیر اثر انگشت رسید، گزارش شواهد، حسابرسی منبع و خروجی نهایی ثبت شد. هیچ ویژگی ظاهر، نسخهٔ تصویر، طرح فنی، عملیات سالن یا مجوز مشتری ساخته نشد. اختلاف نسخه، رسید خارج از فهرست، خوداظهاری به‌جای تأیید و ادعای تأیید منبع در آزمون‌ها رد شدند.

[خروجی ماشینی بازپخش](../../governance/abc_phase06_offline_decision_trace.v1.review.json) و [آزمون این بسته](../../runtime/phase04/tests/test_phase06_offline_decision_trace.py) قابل تکرارند. نتیجهٔ محلی: ۴۷ آزمون پاس شد، شامل ۶ آزمون جدید. خروجی CLI عمداً با کد ۳ پایان می‌یابد؛ این کد یعنی گزارش تولید شد ولی مسیر پایین‌دست باز نشد.

**حد پذیرش:** مسیر منفیِ فاز ۶ آزموده شد. ساخت مشخصات ظاهر از تصمیم حرفه‌ای واقعی، ادغام موتور اجرایی، تأیید مستقل و [تسک ۷۹](https://github.com/abc-platform-org/abc-platform/issues/79) همچنان بازند. هیچ شرطی دربارهٔ هزینه یا استقرار تغییر نکرد.

</div>

## Reproduce

From `runtime/phase04`:

```sh
PYTHONPATH=.:tests python3 -m unittest test_phase06_offline_decision_trace \
  test_phase06_tehran_dry_run test_phase06_uk_reference_drift \
  test_phase06_specialist_review_intake test_phase06_haircut_knowledge test_phase06_evidence_readiness
PYTHONPATH=. python3 -m experiments.phase06_review.offline_decision_trace --fixture
# Expected for replay: exit 3, six review-only diagnostics and no dispatch.
```
