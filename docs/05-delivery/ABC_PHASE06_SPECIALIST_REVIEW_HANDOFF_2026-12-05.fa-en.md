<div dir="rtl" align="right" lang="fa">

# بستهٔ بازبینی متخصص و حقوق استفاده | پایلوت کوتاهی مردانه

- **شناسه:** `ABC-L06-01 / ABC-L06-03 / ISSUE-79`، طبق `ABC-OPS-001 v1.0`.
- **اختیار:** توسعه و بازبینی محلی با دادهٔ ساختگی؛ بدون ارسال برای اشخاص ثالث، پردازش مشتری یا فعال‌سازی سرویس.
- **مبنا و نقطهٔ بازیابی:** کامیت `3083cb1d2436286a95094c2c76e554ea10833928` در [پیش‌نویس ۱۳۷](https://github.com/abc-platform-org/abc-platform/pull/137).
- **مسئول اجرا:** عامل مهندسی به درخواست مالک. متخصص واجد صلاحیت و بازبین مستقل حقوق استفاده هنوز تعیین و تأیید نشده‌اند.

## پروندهٔ دقیق

[شناسنامهٔ نسخهٔ بازبینی](../../governance/abc_phase06_haircut_specialist_review_manifest.v1.review.json) نسخه و هش پروفایل، هش فهرست منابع، هش بررسی حقوق، نسخهٔ پایلوت و اثر انگشت هر شش رسید ساختگی را کنار هم ثبت می‌کند. هیچ رسید ساختگی مشاهدهٔ واقعیِ متخصص نیست. بازار پایلوت هنوز در پرونده تعیین نشده است.

- **متخصص:** روی همین نسخه، مشاهدهٔ انسانی، قواعد توقف در ابهام یا نگرانی، محدودهٔ صلاحیت و حذف گزینه‌های بی‌پشتوانه از تصمیم را ارزیابی کند. نتیجه و دلیل برای هر بند ثبت شود؛ مدرک و امضای واقعی در محل خصوصی نگهداری شوند.
- **حقوق استفاده:** برای هر منبع و هش، دامنهٔ استفادهٔ تجاری، بازتوزیع، ترجمه یا اقتباس، و ورود به پایگاه دانش را جدا بررسی کند. قلمرو، تاریخ صدور و پایان، ناشر، الزام انتساب و مرجع پیگیری ابطال ثبت شوند. دریافت تازهٔ مرجع انگلیس با هش قبلی یکسان نیست؛ بدون بازبینی نسخهٔ جدید، مجوز قبلی فرض نمی‌شود.
- **هماهنگ‌کنندهٔ پذیرش:** بازار هدف و مسئولان مستقل را مشخص کند. رکورد یا هش خوداظهاری جای اعتبارسنجی امضا، صدور و ابطال نیست. تأیید آماده‌سازی بسته هم مجوز عرضه یا توصیه نیست.

## نتیجهٔ نسخهٔ فعلی

کنترل محلی، نبود بازار و تأییدهای تخصصی و حقوقی و تفاوت دریافت یک منبع را جداگانه گزارش می‌دهد. تاریخ اعتبار گذشته یا آتی، پروفایل اشتباه، هش منبع نادرست، بازار ناسازگار، بازبین یکسان برای نقش‌های جدا و درخواست خوداظهاری انتشار، هیچ مجوزی ایجاد نمی‌کنند.

حتی بسته‌ای که از نظر ساختار کامل باشد تنها برای راستی‌آزمایی مستقل قابل ارائه است. بررسی محلی نه اصل مدرک را می‌گیرد و نه امضا و ابطال را تأیید می‌کند. ورود دادهٔ تخصصی به موتور دانش، ارسال به موتور تصمیم و عرضه همچنان غیرفعال‌اند.

</div>

## Reproduce and hand off

From `runtime/phase04`, no network or API is necessary:

```sh
python -m experiments.phase06_review.specialist_review_intake --manifest
python -m experiments.phase06_review.specialist_review_intake --blank > /tmp/abc-haircut-review.json
python -m experiments.phase06_review.specialist_review_intake --check /tmp/abc-haircut-review.json
PYTHONPATH=.:tests python -m unittest -v test_phase06_specialist_review_intake \
  test_phase06_haircut_knowledge test_phase06_evidence_readiness
```

The blank input is intentionally incomplete. The checker accepts opaque
`review:` references rather than personal data. Reference fields are
`reviewer_ref`, `authority_ref`, `signed_record_sha256`, `issued_on`,
`valid_until`, and `revocation_reference`. Specialist metadata also binds
`profile_sha256`, the manifest checklist, and excluded fields. Each rights
entry separately binds `source_sha256`, requested uses, and the market.
Use canonical dates; validity is inclusive of issue date and exclusive of
expiry. Store actual signatures and verification evidence outside the
public repository. A different manifest must receive its own review.

Check mode always exits 3 for a diagnostic report, including a structurally
complete packet, and exits 2 for unreadable, duplicate-key, oversized, or
inconsistent inputs. It never provides an authorization exit. The original
receipt replay, UI, Phase 05 profile, source catalogue, production routes
and gate flags remain unchanged. Rollback is discarding/reverting this
isolated review branch. [Issue 79](https://github.com/abc-platform-org/abc-platform/issues/79)
and formal Phase 06 acceptance remain open.
