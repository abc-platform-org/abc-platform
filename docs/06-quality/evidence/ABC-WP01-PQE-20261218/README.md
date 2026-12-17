<div dir="rtl" lang="fa">

# ABC-WP01 | صورت‌جلسهٔ اجرای PQE و گیت خروج v1.0.0
**تاریخ تهران:** 2026-12-18. **نتیجه واقعی موتور:** NO_GO / BLOCKED، سه گیت از چهار گیت محقق. این سند صورت‌جلسهٔ پذیرش مستقل یا انتشار نیست.

## معیار خروج مالک
- [x] SOURCE: مرجع واحد برای ادامه توسعه (نامزد #227، نه main منتشرشده). Head `21ccd9300d115187887bc22c75869914284946f2`؛ tree `d3efe12148b354d4cf2b99327e5aba082b2a70c1`؛ ۱۶۷ PR (۱۴۶ ancestor، ۱ exact، ۲۰ divergent)؛ ۱۶۲ سرشاخهٔ ممیزی قبلی تغییر نکرده‌اند؛ پنج PR جدید بررسی شدند. main `2ccdd9ffb58d697daa10ebce06ad0367f181fdd8` با یک merge commit خاص خود diverged است اما tree همان merge base `ff984513fe167c741e40fc686458da74cfb2ecaa` است؛ تغییر محتوایی گم‌شدهٔ main در آن commit مشاهده نشد.
- [ ] NO-LOSS: ۲۰ PR غیرancestor؛ ۳ مورد (#120/#121/#124) همهٔ فایل‌های مستقیم byte-identical؛ ۱۷ مورد باقی: ۴۱ ردیف تغییر متفاوت و ۳۴ ردیف مسیر غایب (تعداد ردیف PR×فایل، نه فایل منحصربه‌فرد). وجود در شاخه‌های اصلی‌شان محفوظ است، اما معادل پوشش معنایی در مرجع نیست؛ هیچ‌کدام خودکار بسته یا ادغام نشود. گیت سخت FAIL.
- [x] TEST: چهار check دقیق #227 موفق؛ actual actions checkout merge `2abd65a85548436da654a6d639818933775234d1` با tree کاملاً معادل head و دو والد ثبت‌شده. Foundation 1215 مورد: 1203 اجرا/قبولی، 12 skip که دقیقاً همان 12 هویت جداگانه در Chromium+PG16 اجرا و PASS شدند؛ Issue82 مستقل 12/12، صفر skip/error. Prototype 64/64 و browser 5/5. شمار مجموعه‌ها جمع نمی‌شود. هر دو ZIP واقعی دریافت، SHA256 با GitHub منطبق و محتوا/شناسهٔ تست‌ها/GO محدود PQE کنترل شد. این اثبات CI همان نسخه است، نه اجرای تازهٔ کامل Runtime در این نشست، نه معادل collection تاریخی pytest 1243.
- [x] ROLLBACK: ref بازیابی `recovery/abc-wp01-20261218` دقیقاً در head مرجع. شاخهٔ موقت `qa/abc-wp01-rollback-drill-20261218` واقعاً از head به #226 `684646bce61e4b806585c44554dd5e9ac8981521` (tree `3d4ac9b0ba683ee7f7b9df676041735954536adf`) برگشت و سپس fast-forward به head؛ خواندن ref هر سه نقطه تأیید شد؛ main بدون تغییر. فقط بازگشت سورس، نه بازیابی DB/محیط مقصد.

## اجرای موتور مالک
Commit دقیق PQE `b6065ee7c613a3f3f4d67311718cdf14a9dd85ad`، ۳۸ فایل اجرایی و pyproject از GitHub با SHA blob محاسبه و کنترل شدند؛ tree موتور `bb29881853a05917b80eb6733a0117df033e2379`. بدون بازنویسی موتور، چهار hard goal با اسکریپت پذیرش شاهد و probe خصمانهٔ مستقل از رگرسیون محصول اجرا شد: SOURCE MET؛ NO-LOSS NOT_MET؛ TEST MET؛ ROLLBACK MET؛ ۹/۹ رد مورد خطای عمدی (PR گم‌شده، tree متفاوت، ancestry drift، CI tree متفاوت، job skip، شناسه skip گم شده، هش نامعتبر، بازگشت ناقص، تأیید اسمی بدون شاهد). [خلاصه نتیجهٔ PQE](pqe-summary.json) و لینک اصل CI. SHA256 گزارش واقعی: 4013df44f073a264188d568c0a4a8e4c8ff13976de2b8825176381ee72e151fd؛ snapshot: b30e0a6769bd95b8e755779cbfbe4b3c6957fd3e9f49a0c9fdb7cc2f4a2808cf؛ verifier: 0f0ded89f04c13f4534af9dbb72e17841e129e2eb0e8780713651b6e3c29c5e8. فایل خام ZIP، snapshot کامل و گزارش خام دوباره در ریپوی عمومی منتشر نشده‌اند؛ فقط خلاصهٔ فاقد داده حساس، hash و لینک رسمی ثبت می‌شود. خروج کد ۱ در NO_GO کاملاً عمدی است.

## شواهد خارجیِ بازیابی و نسخه
- [CI Foundation](https://github.com/abc-platform-org/abc-platform/actions/runs/50068198786/job/154356424029) و [PR #227](https://github.com/abc-platform-org/abc-platform/pull/227)
- [Issue82 artifact](https://github.com/abc-platform-org/abc-platform/actions/runs/50068198786/artifacts/17124672958) SHA256 b99e6394efc5707e7cfe58e2d8de7aad137df04740961135eb10b18867830087
- [Browser+PG artifact](https://github.com/abc-platform-org/abc-platform/actions/runs/50068198786/artifacts/17124627079) SHA256 ffa0a60e03b14c401179b31e73fda9d991b678efc37faf15b2da79217e1ac820
- [Recovery branch](https://github.com/abc-platform-org/abc-platform/tree/recovery/abc-wp01-20261218). راه بازگشت نسخه بعد فقط روی شاخهٔ آزمایشی/نسخهٔ مجاز پس از verify ref/lease؛ هرگز reset main یا محیط مشتری. شاخهٔ اصلی و PRهای اصلی دست‌نخورده‌اند.

## دفتر تطبیق ۲۰ PR (خلاصه؛ ردیف‌های کامل در شواهد خصوصی)
| PR | head | برابر | متفاوت | غایب | disposition |
|---|---|---:|---:|---:|---|
| #73 | 0786bd738a2b | 0 | 1 | 7 | OPEN — semantic review |
| #75 | 9fff1f1550d9 | 0 | 5 | 6 | OPEN — semantic review |
| #76 | 01410e4f5653 | 0 | 4 | 6 | OPEN — semantic review |
| #93 | eb701b172883 | 0 | 1 | 1 | OPEN — semantic review |
| #102 | 90ef623a634a | 1 | 1 | 0 | OPEN — semantic review |
| #118 | 73e14709224e | 1 | 5 | 0 | OPEN — semantic review |
| #119 | 7abbbebab93f | 2 | 7 | 0 | OPEN — semantic review |
| #120 | d57cdfcc3533 | 11 | 0 | 0 | EXACT FILES — review before close |
| #121 | dd5b482cfa98 | 7 | 0 | 0 | EXACT FILES — review before close |
| #122 | e35f858ba62c | 1 | 5 | 0 | OPEN — semantic review |
| #123 | 04ddb7e192a6 | 2 | 4 | 0 | OPEN — semantic review |
| #124 | d5f40eff1c05 | 7 | 0 | 0 | EXACT FILES — review before close |
| #130 | b24981eb9521 | 0 | 0 | 1 | OPEN — semantic review |
| #131 | 295e52e29eaf | 0 | 3 | 1 | OPEN — semantic review |
| #134 | d05b2b8606c0 | 0 | 2 | 2 | OPEN — semantic review |
| #135 | 141253d440d3 | 1 | 1 | 1 | OPEN — semantic review |
| #136 | 42b8e150d10c | 0 | 2 | 3 | OPEN — semantic review |
| #164 | 0760956287e5 | 0 | 0 | 3 | OPEN — semantic review |
| #165 | 2097c9ddbe99 | 0 | 0 | 2 | OPEN — semantic review |
| #219 | 320980c1f96e | 0 | 0 | 1 | OPEN — semantic review |

## دستور دقیق تکمیل تنها گیت باقی‌مانده
ترتیب بدون تغییر دامنه، به همراه مسئول نقش (مسئول انسانی هنوز باید تعیین شود؛ هیچ امضای ساختگی):
1. **#134/#135/#136 — پلتفرم، معماری، QA**: crosswalk مدارک تاریخی #80 و #82؛ #224/#225/#226 شاهد بازیابی و آزمون correlated دارند ولی تفاوت فایل‌های مستقیم هنوز باقی. تطبیق تک‌تک موارد با راه‌حل فعلی، جلوگیری از عقب‌گرد هویت/قرنطینه، تست continuation مثبت مستقل و تصمیم صریح. هیچ فایل تاریخی را به‌جای قرارداد جدید جایگزین نکنید.
2. **#73/#75/#76 — دانش، امنیت، حقوق منابع**: حدود دانلود/حقوق و provenance، version validation، 0029 migration conflicts، نگاشت receipt/رد منبع غیرمجاز به نسخهٔ فعلی؛ migration خام و مدارک حقوقی را بدون ratification وارد نکنید.
3. **#93/#102 — QA و معماری**: ادغام قدیمی PQE و audit خط مبنا با موتور سخت فعلی و گیت‌های جدید تطبیق داده شود. مستند کنید چرا جایگزین شده یا آزمون منحصر به‌فردی را بازیابی کنید؛ قرارداد قبلی نباید گیت جدید را تضعیف کند.
4. **#118/#119/#122/#123/#131 — مشاوره و UX**: تطبیق با #126/#127، تضمین حفظ تضاد و توقف ابهام، walkthrough و معیارهای مرورگر، هر تفاوت از پذیرش انسانی متمایز. #120/#121/#124 به دلیل تطابق تمام فایل‌های مستقیم گزینهٔ superseded-by-exact هستند، تعیین تکلیف رسمی با بازبین.
5. **#130 — UX**: رسید قدیمی و شش مرجع تصویری به #21 و برنامه دستگاه حقیقی پیوند بخورد، شاهد آفلاین به جای تأیید دستگاه واقعی نشود.
6. **#164/#165 — محصول و مالک زیرساخت**: مدارک پذیرش خصوصی و پیشنهاد هزینه را به WP10 و #63 HOLD پیوند دهید؛ هیچ بودجه یا ایجاد محیطی به صورت ضمنی تصویب نشود.
7. **#219 — MM audit**: audit تاریخی به دفتر اجرایی مرجع پیوند داده شود؛ هیچ ادعای تاریخی بدون شاهد نسخه جاری تیک نخورد.
8. برای هر اختلاف از فهرست فایل‌های PR و snapshot دارای هش: شناسهٔ نیازمندی، علت تغییر، شاهد عملکرد/عدم رگرسیون، مقصد موجود یا RESTORE/DEFER با تصمیم مجاز و دلیل (نه حذف قلم B)، شاهد بازبین مستقل. پس از هر اصلاح نامزد جدید SHA/tree، recovery جدید، CI کامل و replay. سپس اجرای دوباره PQE تا چهار hard gate MET و اخذ تصمیم مستقل. 
9. تا آن زمان هیچ تیک کلی WP01، هیچ پذیرش WP02، هیچ release، هیچ merge main؛ #63 HOLD ثابت. این شاخه فقط دفتر و شاهد است و تغییر runtime ندارد.

</div>
