<div dir="rtl" align="right" lang="fa">

# تسک ۸۲ | زنجیرهٔ محلی با یک شناسهٔ ردیابی و بازیابی پس از خرابی

- **شناسهٔ اجرا:** `ABC-L04-ISSUE82-TRACE-02 / P04-07`
- **حاکمیت:** `ABC-OPS-001 v1.0`؛ دامنهٔ مجاز فقط تست محلی داده‌های ساختگی و ثبت شاهد است.
- **نقطهٔ بازگشت:** پیش‌نویس ۱۳۴، کامیت `d05b2b8606c02898ebe137eac8156aaf96cd233b`. بازگشت با کنارگذاشتن یا بازگردانی شاخهٔ تست؛ تغییر مهاجرت یا استقرار وجود ندارد.
- **مسئول اجرا:** عامل مهندسی به درخواست مالک؛ **بازبین مستقل:** هنوز تعیین نشده.

## شاهد و مرز پذیرش

| نقطه | چیزی که سنجیده شد |
| --- | --- |
| ورود ۰۱ تا پاسخ‌های ۰۲ | رخداد ایجاد جلسه از رسید ورودی امضاشده بازیابی شد. هر چهار پاسخ همان شناسهٔ ردیابی رخداد ایجاد را دارند، نه یک شناسهٔ تازه از میانهٔ مسیر. |
| سیاست ۱۴ و شاهد ۰۳ | نسخه‌های ۱ تا ۴، چهار تصمیم جداگانهٔ سیاست ساختگی و چهار شاهد تأییدشده با پاسخ، سالن، شعبه، جلسه و رخداد اصلی تطبیق دارند. هش هر شاهد مستقل محاسبه شد. |
| تحلیل ۰۴ و دانش ۰۵ | دو فرایند جداگانه روی همان جلسه کار کردند. هش فهرست شواهد و بایت‌های تحلیل و دانش با رسیدهای ثبت‌شده تطبیق دارند. مسیر خروجی دانش در وضعیت انتظار مجوز می‌ماند. |
| بازبینی ۰۶ پس از خرابی | قبل از نوشتن رسید، فرایند قطع و زمان اجاره واقعاً منقضی شد. از سه فرایند جایگزین، فقط یکی یک رسیدِ «مسدود به‌دلیل نبود منبع تخصصی» نوشت؛ رسید تأیید یا توصیه صادر نشد. |
| لغو رضایت یا تغییر ایستگاه در زمان قطعی | هر حالت جداگانه، پس از قطع فرایند و قبل از شروع دوباره‌اش رخ داد. فرایندهای تازه نتوانستند کار نامعتبر را بردارند یا رسید جدید بنویسند. زنجیرهٔ شواهد قبلی تغییر نکرد. |
| صف خطا و تکرار | خرابی تکراری به صف خطا می‌رود. بازگرداندن دستیِ کنترل‌شده فقط برای درخواست دقیق، یک‌بار و در محیط آزمایشی آزموده شد. پیام پایین‌دستی برای ۰۶ یا ۰۷ ثبت نشد. |

**تصمیم:** بخش آزمون محلی و بازبینیِ بدون توصیه برای تسک ۸۲ شاهد قابل بازتولید دارد؛ پذیرش رسمی، اجرای مثبت تصمیم بر دانش تخصصیِ تأییدشده و استقرار خصوصی همچنان بازند. هیچ شرط پذیرش فاز یا اجازهٔ انتشار تغییر نکرد.

</div>

## Reproduce

Use the ten loopback-only role DSNs in the Foundation workflow with a single
fresh disposable PostgreSQL 16 database named `abc_phase04_ci`. Run the standard
34-migration bootstrap from the repo root. From `runtime/phase04`:

```sh
export ABC_ENV=LOCAL_INTEGRATION_ONLY PYTHONPATH=.:tests
python tests/run_issue82_local.py
```

The strict runner must execute exactly 12 tests with zero skips. It includes the
previous nine cases, the two worker-downtime cases, and the earlier standalone
trace check through the held ENG05 outbox. The test uses ordinary fixture
authority only, with a manually scoped administrator seed for ENG06. It does
not promote the legacy fixture to canonical managed v3 or wire a production
edge. The public entry event version 0 and subsequent answer versions 1–4
are joined by the established fixture session ID. No photos or real records are used.

Evidence cross-references: [#81](https://github.com/abc-platform-org/abc-platform/issues/81)
for the gate evidence inventory, [#82](https://github.com/abc-platform-org/abc-platform/issues/82)
for scoped workflow acceptance, [#80](https://github.com/abc-platform-org/abc-platform/issues/80)
for binding ownership, [#79](https://github.com/abc-platform-org/abc-platform/issues/79)
for professional rights and independent review, and [#63](https://github.com/abc-platform-org/abc-platform/issues/63)
for the private staging hold. Do not convert the local PostgreSQL pass into a
managed-staging, real-device, P2 decision, ENG07 or customer-release pass.
