<div dir="rtl" align="right" lang="fa">

# شاهد محلی ادامهٔ جلسهٔ مشاورهٔ کوتاهی مردانه

- **شناسهٔ کار:** `ABC-L05-02 / P04-01`
- **نسخهٔ دستورالعمل:** `ABC-OPS-001 v1.0`
- **نقطهٔ بازیابی:** شاخهٔ نامزد فاز ۰۵، کامیت `02c97c33ff14d911ef9cfe19735f8651736aa040`
- **مسئول اجرا:** عامل مهندسی پروژه به درخواست مالک؛ **بازبینی مستقل:** هنوز تعیین/ثبت نشده.
**دامنهٔ مجاز:** دادهٔ ساختگی، محیط محلی یک‌بارمصرف و شاخهٔ مرور. بدون تغییر پیش‌نمایش منتشرشده، قراردادهای منجمد، شاخهٔ اصلی، محیط مشتری یا مجوز انتشار.

## نتیجه

| مسیر | شاهد |
| --- | --- |
| ادامه بعد از خروج اجباری در نمونهٔ اختصاصی مردانه | دو پاسخ ساختگی ذخیره شدند؛ فرایند پس از ثبت ایستگاه توقف خاتمه یافت. فرایند تازه با همان شناسه سؤال سوم را گرفت؛ پاسخ سوم در تلاش مجدد همان رسید را برگرداند و فقط یک ردیف به تاریخچه افزود. |
| لغو رضایت آزمایشی | پیش از ادامه پس از راه‌اندازی دوباره، نمایش سؤال و ثبت پاسخ جدید رد شدند. پس از ادامه و سپس لغو، رسید قبلی هم دوباره تحویل نشد. |
| رقابت دو درخواست | فقط یکی از دو درخواست هم‌زمان با نسخهٔ یکسان اجازهٔ ادامه گرفت. |
| کنترل زیربنایی تراکنش | در آزمون جداگانهٔ پایگاه محلی، ادامه به نسخهٔ چهار و ثبت پاسخ سوم به نسخهٔ پنج رسید. دو پاسخ اولیه دست‌نخورده ماندند؛ سه رسید پاسخ، یک رسید ادامه و چهار رکورد صف رویداد (ایجاد جلسه و سه پاسخ) ثبت شد. با لغو پیش از ادامه، وضعیت متوقف ماند و نه رسید ادامه و نه پاسخ جدید ثبت شد. |

**تفکیک دامنه:** آزمون اول از همان برنامه‌ریز و گراف ۸۵ حالتی پروفایل ساختگی مردانه استفاده می‌کند، اما موتور ذخیره‌سازی آن فقط ابزار آزمون محلی است. آزمون دوم از نویسندهٔ واقعی پاسخ و کارگزار آزمایشی رضایت در پایگاه محلی با پروفایل عمومی ساختگی مو استفاده می‌کند. این دو شاهد به معنی اتصال پروفایل مردانه به مسیر مجاز مشتری یا ذخیره‌شدن جلسه در فایل نمایشی مرورگر نیستند.

</div>

## Reproduce and review

- Runtime: Linux, Python 3.12; PG 16.16 UTF-8 on disposable TCP loopback, 34 existing migrations. No hosted DB, paid API, network service outside loopback, or customer identifiers used. The test workload principal is synthetic and does not validate managed PKI. API startup was recreated; database daemon outage/PITR was not claimed. The separate haircut child was forcibly stopped after the committed pause and restarted from the same disposable database.
- Results executed: 4 dedicated haircut checkpoint cases, 13 PostgreSQL consent/resume cases, 15 signed PostgreSQL answer regressions and 32 targeted Phase 05 regressions, all without skips. The unchanged offline HTML rebuilt to the same 85-state graph.
- From `runtime/phase04`:

```sh
export ABC_ENV=LOCAL_INTEGRATION_ONLY PYTHONPATH=.:tests
python -m experiments.phase05_profiles.checkpoint_acceptance
python -m experiments.phase05_profiles.build_pilot_preview --check
python -m unittest -v test_eng02_consultation test_phase05_pilot_preview \
  test_phase05_golden_profile_review test_phase05_review_packet
# For PG, use a fresh fixture database and the documented DSNs.
python tests/bootstrap_postgres.py
python experiments/consent_resume/run_acceptance.py
python -m unittest -v test_eng02_signed_pg
```

The existing [resume fixture](../../runtime/phase04/experiments/consent_resume/README.md)
documents database and local-only roles. Keep #80 ownership, #82 correlated synthetic execution,
#79 independent professional rights, and #63 independent private staging gates open.
Actual iPhone VoiceOver and full Phase 03 acceptance are tracked separately.
Production resume remains held by the baseline adapter.
Rollback: discard the detached review branch or revert its isolated commit; no migration,
default server route, frozen artifact or deployed website is touched.
