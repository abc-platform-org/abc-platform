<div dir="rtl" align="right" lang="fa">

# نتیجهٔ فنی اختلاف نسخه و شرایط بستن پروندهٔ کوتاهی

- **شناسه:** `ABC-L06-01 / ABC-L06-03 / ISSUE-79`؛ `ABC-OPS-001 v1.0`.
- **مبنا و بازگشت:** [پیش‌نویس ۱۳۸](https://github.com/abc-platform-org/abc-platform/pull/138)، کامیت `1c1edcfed5784576bf2bf772e913a13f3c649aa1`.
- **مسئول اجرای این بررسی:** عامل مهندسی به درخواست مالک. بازبین مستقل تخصصی و حقوق استفاده هنوز تعیین یا ثبت نشده‌اند. هیچ تماس، هزینه، استقرار یا استفادهٔ مشتری انجام نشده است.

## نتیجهٔ اختلاف نسخهٔ منبع انگلیس

از [نقشهٔ رسمی شغل آرایشگری](https://occupational-maps.skillsengland.education.gov.uk/maps/occupation/OCC1273) دو بار دریافت انجام شد. دو پاسخِ امروز از لحاظ بایت‌ها یکسان‌اند. بخش صریحِ بند مهارت ۱۳ در هر دو با نرمال‌سازی فاصله‌ها همان اثر انگشت را دارد. [سابقهٔ نسخهٔ خود استاندارد](https://skillsengland.education.gov.uk/apprenticeships/st1273-v1-0) جداگانه بازبینی شد. این شواهد برای یک **کاندید مرجع فعلی** کافی‌اند، نه اثبات برابری متن فعلی با نسخهٔ قدیمی.

هش هر دو دریافت تازه با هش ثبت‌شدهٔ قبلی متفاوت است. چون اصل نسخهٔ قدیمی در این پرونده در دسترس نبود، منشأ تفاوت و برابری مفهومی نسخهٔ قدیمی و فعلی اثبات نشده است. هش قبلی جایگزین نشد. متن خام منتشر نشد. [شرایط ناشر](https://occupational-maps.skillsengland.education.gov.uk/terms-conditions/) دربارهٔ انتساب و استثناها جداگانه اعمال می‌شود؛ ثبات یک بند مجوز حقوقی نیست.

[شاهد قابل بازتولید](../../governance/abc_phase06_occ1273_locator_recapture.v1.review.json) فقط فراداده و اثر انگشت دو دریافت را ذخیره می‌کند. فایلِ تازه برای بازبینی مستقل معرفی می‌شود، نه برای ورود به موتور دانش. پیش‌بررسی قبلی همچنان اختلاف را به‌عنوان مانع گزارش می‌کند.

## پروندهٔ خروج

| تصمیم یا شاهد | وضعیت کنونی | معیار ثبت پایان |
| --- | --- | --- |
| آماده‌سازی مهندسی | انجام شد | شناسهٔ پایلوت، شش رسید ساختگی، شناسنامهٔ دقیق، وضعیت منابع و کنترل رد مدارک ثبت شده‌اند. |
| بازار و محل نخست | در پروندهٔ جاری پیدا نشد | کشور و، در صورت تفاوت مقررات محلی، شهر یا ایالت محل کار نخست به تصمیم مالک ثبت شود. کشورِ منبع یا منطقهٔ سرور، بازار پایلوت نیست. |
| بازبین تخصصی | امضا ثبت نشده | متخصص آرایشگری واجد صلاحیت در بازار انتخاب‌شده، قواعد توقف و پروفایل دقیق را با مدرک صلاحیت قابل‌راستی‌آزمایی، تاریخ و دامنه تأیید یا رد کند. |
| بازبین حقوق استفاده | امضا ثبت نشده | برای هش دقیق هر منبع، مرجع صاحب حق، مجوز استفادهٔ موردنظر، انتساب، استثناها، انقضا و مرجع پیگیری ثبت شود؛ برای مرجع انگلیس تصمیم جدا دربارهٔ نسخهٔ جدید لازم است. |
| انتشار | متوقف | شواهد بالا، بازبینی مستقل و گیت‌های معماری/امنیت/استقرار در محدودهٔ مجاز جداگانه تأیید شوند؛ هیچ تیک خودکار به‌خاطر قبولی آزمون. |

**حکم فعلی:** آماده‌سازی مهندسی برای تحویل به بازبین کامل است. تسک ۷۹ و پذیرش فاز ۰۶ را نمی‌توان بدون تصمیم بازار و شواهد مستقل بست. هیچ تغییر در نسخهٔ منتشرشده، کاتالوگ، مسیر اجرا یا پرچم‌های مجوز انجام نشده است.

</div>

## Verify

From `runtime/phase04`, using local captures that were obtained separately
from the official public source under its terms:

```sh
python -m experiments.phase06_review.uk_reference_drift map1.html map2.html
PYTHONPATH=.:tests python -m unittest test_phase06_uk_reference_drift \
  test_phase06_specialist_review_intake test_phase06_haircut_knowledge test_phase06_evidence_readiness
```

The command reports metadata only. A diagnostic report returns 3, malformed
or ambiguous input returns 2. It neither authenticates source rights nor
accepts a historic equivalence claim. This run reproduced the stored report
byte for byte using the same saved inputs; 35 tests passed. Rollback:
discard/revert this review-only branch. No deployed rollback is needed.
