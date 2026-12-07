<div dir="rtl" align="right" lang="fa">

# بستهٔ آزمون آفلاین آیفون | استودیوی ABC

**شناسه:** `ABC-L07-DEVICE-0.1.0` · **مرجع:** `ABC-L07-03` · **دستورالعمل:** `ABC-OPS-001 v1.0` · **تاریخ:** ۷ دسامبر ۲۰۲۶

**مبنا و بازیابی:** [پیش‌نویس ۱۷۹](https://github.com/abc-platform-org/abc-platform/pull/179)، کامیت <bdi>1d5be4cc10f9f6ce48a882eb769a60ca56307e84</bdi>. **مسئول:** مهندسی ABC برای ساخت و آزمون مرورگر؛ آزمایشگر دستگاه واقعی و متخصص مستقل جداگانه‌اند.

**فایل تحویل:** `ABC-Phase07-iPhone-Offline-0.1.0.html`، یک سند خودبسنده با نمونه‌های ساختگی. اثرانگشت فایل:

```text
b00a8c4cd74284436e64646f4d4d2ea6f4b029149b4d335587c6704e12d8d48e
```

## کار آزمایشگر دستگاه

۱. فایل را با نمایشگری باز کنید که اجرای صفحهٔ تعاملی را پشتیبانی کند. وقتی بخش وضعیت «آماده است» را نشان داد و دکمه‌ها فعال شدند، می‌شود آزمون را اجرا کرد. اگر پیش‌نمایش فایل روی «آماده‌سازی» ماند، نتیجه «اجرا نشده» است، نه شکست هسته یا قبولی. هیچ مجوز دوربین، بارگذاری یا اتصال به سرویس لازم نیست.

۲. بدون اینترنت «اجرای همهٔ آزمون‌ها» را بزنید. انتظار: چهار نمونه قابل بررسی، با صفر پیکسل تغییرکرده در خارج ناحیه و قسمت محافظت‌شده، و یک کنترل با تغییر عمدیِ یک پیکسل که رد می‌شود. متن رسید پایین صفحه را با کد نسخه و نتیجه نگه دارید. مدل دستگاه، نسخهٔ سیستم‌عامل و نام برنامه‌ای را که فایل را باز کرد جداگانه ثبت کنید.

۳. روی کارت شمارهٔ ۱ حالت گرم را بررسی کنید، بعد سرد را. با عوض‌شدن انتخاب، خروجی قبلی باید پنهان و پس از بررسی، خروجی جدید کنار همان اصل ظاهر شود. «نور ناکافی» را انتخاب کنید: باید توضیح عکس مجدد جای تصویر ظاهر شود. در «آزمون خطای عمدی» هم هیچ خروجی مردود نمایش داده نمی‌شود. صفحه را از نو باز کنید: رسید قبلی نباید باقی بماند.

**آزمون مهندسی:** فایل با شبکه خاموش و شبیه‌سازی لمس در Chromium و WebKit لینوکس، در عرض‌های ۳۲۰ و ۳۹۰ پیکسل اجرا شد. رفتار رد، تغییر حالت، رسید و بازنشانی بررسی شدند. این آزمون جای پذیرش Safari روی آیفون را نمی‌گیرد.

**دامنهٔ شاهد:** فایل از تصاویر ازپیش‌ساختهٔ نسخهٔ ثبت‌شده استفاده و پیکسل‌ها را همان‌جا روی مرورگر دوباره اندازه‌گیری می‌کند. چهار پیام عکس‌مجدد بازپخش نتیجهٔ موتورند، نه اندازه‌گیری زندهٔ دوربین. مدت ثبت‌شده، زمان رمزگشایی و شمردن پیکسل مرورگر است، نه توان مدل یا ظرفیت محیط تولید. فایل دادهٔ واقعی، مجوز مشتری، نگهداری خصوصی سروری، کیفیت موی واقعی یا تأیید مستقل فاز ۷ را اثبات نمی‌کند. دستگاه واقعی در زمان ساخت آزموده نشده؛ فاز ۸ شروع نشده است.

</div>

## Build and verify

Use the pinned phase04 dependencies. From `runtime/phase04`:

```sh
python -m experiments.phase07_visual.device.build_probe ABC-Phase07-iPhone-Offline-0.1.0.html
python -m experiments.phase07_visual.device.verify_browser ABC-Phase07-iPhone-Offline-0.1.0.html --engine chromium --binary /path/to/chromium
```

Building requires the exact baseline Git object to verify the shipped engine source. The probe is offline and ephemeral: deliver only the generated HTML; no uploads, host deployment, front-end entry points, production contracts or migrations change. Rollback is discarding the probe branch and keeping the parent qualification packet.

<div dir="rtl" align="right" lang="fa">

## مسیر جایگزین: آدرس مستقیم و آفلاین سافاری

پیش‌نمایش فایل روی آیفون مالک، رابط را نمایش داد اما اسکریپت آزمون اجرا نشد و رسید خالی ماند. این وضعیت «اجرا نشده» است. به‌جای بازکردن فایل قبلی، همهٔ متن `ABC-Phase07-Safari-Address.txt` را یک‌جا کپی کنید، در نوار آدرس یک تب تازهٔ سافاری بچسبانید و «برو» را بزنید. این متن یک آدرس محلیِ خودبسنده است که با <bdi>data:text/html</bdi> آغاز می‌شود؛ فایل متنی خودش آزمون را اجرا نمی‌کند. اگر سافاری به‌جای صفحهٔ آزمون، پیشنهاد جست‌وجو یا صفحهٔ خالی نشان داد، ادامه ندهید و نتیجه را «اجرا نشده» ثبت کنید. هیچ تنظیم امنیتی را تغییر ندهید.

بعد از دیدن «آماده است»، «اجرای همهٔ آزمون‌ها» را بزنید. بسته، همان HTML تأییدشدهٔ قبلی را بدون تغییر و بدون سرور باز می‌کند. تمام مراحل از آدرس مستقیم در WebKit لینوکس با شبکه خاموش روی عرض‌های ۳۲۰ و ۳۹۰ پیکسل گذشتند. واردکردن آدرس در سافاری آیفون واقعی هنوز تأیید نشده است؛ این مسیر تأیید فاز ۷ یا شروع فاز ۸ نیست.

</div>

From `runtime/phase04`, generate from the previously verified offline file only:

```sh
python -m experiments.phase07_visual.device.build_safari_url ABC-Phase07-iPhone-Offline-0.1.0.html ABC-Phase07-Safari-Address.txt
python -m experiments.phase07_visual.device.verify_browser ABC-Phase07-Safari-Address.txt --data-url --engine webkit --binary /path/to/wpe/MiniBrowser
```

Address file SHA-256: `f2ceb2e6387f53a89389affddd6be35bbd8bb4d94407c6357395c44953845cc6`. This is a local delivery-only change (recovery: prior draft #180 at `b9b081c7f61b9c4239835119b6cc785c1ef26831`). Do not add external assets or run it in an existing site's origin.
