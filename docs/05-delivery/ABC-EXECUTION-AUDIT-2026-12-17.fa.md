# ABC — ممیزی مهندسی سخت‌گیرانه و برنامهٔ اجرای مرحله‌به‌مرحله
**شناسه ABC-AUDIT-20261217 · v1.0 · 2026-12-17 · وضعیت: NO-GO انتشار**
مبنا: [main](https://github.com/abc-platform-org/abc-platform/commit/2ccdd9ffb58d697daa10ebce06ad0367f181fdd8)؛ کاندیدای جاری [#218](https://github.com/abc-platform-org/abc-platform/pull/218) در `b7db1e9cef2d0d9685dac1cd55b22242e453329a`، بر #217. این سند بر main نوشته شده ولی شواهد کاندیدا را جدا نگه می‌دارد؛ با ادغام سند، کاندیدا پذیرفته نمی‌شود.

## ۱. مأموریت و خط پایان
منشور، PRD و SYSTEM_ARCHITECTURE مرجع‌اند: سیستم سالن‌محور، کار حضوری متخصص و مشتری در یک صفحه؛ رضایت → مشاوره تطبیقی → شواهد → ظاهر → پیش‌نمایش کنترل‌شده → انتخاب → امکان‌سنجی → برنامه فنی → تأیید متخصص → عملیات سالن. حق انتخاب مشتری با تأیید فنی، رزرو یا فروش یکسان نیست. لانچ P13 فقط با ۱۸ قابلیت سالن، ۱۹ موتور، ۱۱ خانواده خدمت، ۲۶ قابلیت استودیو و ۲۰ گروه نیازمندی مصوب (ABC_FULL_LAUNCH_A_TO_B_FA.md)؛ P14/15 توسعه بعد از لانچ، بدون حذف تعهدات A→B. تشخیص یا خدمت خودکار خانگی خارج از مرز مصوب است.
مرجع جاری برنامه: [v1.2 در #218](https://github.com/abc-platform-org/abc-platform/blob/b7db1e9cef2d0d9685dac1cd55b22242e453329a/docs/05-delivery/ABC_EXECUTION_PLAN_TO_LAUNCH_FA.md). برچسب مرحله رسمی تابع همان برنامه و ماتریس نیازمندی است.

## ۲. وضعیت واقعی و شواهد
| حوزه | نتیجه | تفسیر |
|---|---|---|
| حاکمیت P00–02 | پذیرش طراحی #19؛ نه runtime | baseline را حفظ کن |
| P03 تجربه | #21 و مسیر مرور | پذیرش واقعی با متخصص و Safari هنوز مستقل لازم |
| P04 | ۱۰/۱۰ gate باز در governance/phase04_readiness.v1.json | مانع بسته‌شدن زیرساخت |
| P05–06 | #126 و #125/#127، #134–139 | resume/handoff و بسته‌ها؛ نه ادعای پذیرش کلی |
| P07 | #140–144 سپس #175–218 | توسعه آفلاین قابل مشاهده؛ خروجی مشتری ممنوع |
| P08/09 | #145–149 و #150–153 | طرح revision و technical approval؛ نیاز به شواهد زنده |
| P10 | #154–163، #166–174 | #160 HOLD؛ #163 ده مرحله fixture در desktop/mobile، #166 سه route نوبت PostgreSQL؛ نه staging واقعی، نه کسب‌وکار کامل |
| P11–13 | بدون پذیرش نهایی اثبات شده | BLOCKED |
| CI | ۱۴ check موفق در exact #218 از سه workflow | scope محدود؛ نه ارزیابی مستقل فیزیکی/صورتحساب |
| تست ممیزی | ۱۹ فایل JS بالادستی همان commit با تطبیق hash blob؛ Node 24.24.0؛ node --test *.test.mjs: 38/38 | تست کوچک اضافه شکست خورد؛ محصول PASS نیست |
| کیفیت بصری | #211: روشنایی 4/4؛ bangs/curly/base 0/4؛ near-part 10/764، بهترین 62/764 در برابر 85% موردی | NO-GO |
| نمونه strict/lenient #215 | strict: 38/938 واقعی، 37 false protected (36 twins طراحی‌شده، یک skin-mark متمایز)؛ lenient: 916/938، 230 mixed و 351 nonhair | trade-off خطرناک؛ کاهش آستانه ممنوع |
| photo reference v28 & v29 | چهار عکس عمومی مجاز برای ارزیابی داخلی دارای label توسعه‌دهنده؛ E61=4→6/36، E64=0/28، false protected=10→8؛ هر چهار مورد uncertain | NO-GO؛ v29 نیاز به مرجع مستقل فیزیکی غیرانسانی |
| #217 | هشت پروتکل fictitious؛ نه cohort واقعی | حق استفاده، داور مستقل، دستگاه واقعی لازم |
| latest live_capture/README-FA.md | v0.2 private review: H07 copper rim و hard forehead boundary رد شده؛ تحلیل پیش‌فرض بدون محصول؛ recolor فقط در review صریح روی همان دستگاه | نه انتشار مشتری |

## ۳. دفتر نقص و مانع
| ID / شدت / وضعیت | مشکل و منبع | معیار بسته‌شدن |
|---|---|---|
| ABC-B01 P1 REPRODUCED | live_capture/session.mjs: در fixture مصنوعی analysisTtlMs=1 و تحلیل سنکرون 30ms که count-only برمی‌گرداند، timer به علت انسداد event loop اجرا نمی‌شود؛ captureAccepted=true، analysisExecuted=true، QUALITY_VALIDATION_PENDING پس از deadline. | تست قرمز زمان‌بندی، کنترل elapsed monotonic پیش/پس تحلیل، کنترل generation/cancel؛ worker/cooperative abort طبق طراحی؛ wipe بدون خروجی stale. تست sync، async، pause، cancel، restart، deadline. |
| ABC-B02 P0 RECORDED | تمامیت matte: ورود protected، mixed/nonhair و E64=0/28؛ #211/#215/v28 | gateهای موجود هر مورد، نه متوسط؛ حفظ deny، abstain و hair-only، ارزیابی از مرجع holdout مستقل |
| ABC-B03 P1 RECORDED | H07 خط پیشانی سخت و حاشیه مسی در private review | اصلاح ریشه‌ای compositing/material، ارزیابی blind و دوربین واقعی بدون تغییر معیار |
| ABC-B04 P0 BLOCKED | مرجع فیزیکی تفکیک strand / matte با نور زوج، تجهیزات تأیید نشده (v29)؛ برچسب developer جایگزین ground truth نیست | مجوز تجهیز/پروتکل، طراحی و holdout جدا، v24/v28 frozen، v7 blind؛ جفت با/بدون رشته، کالیبراسیون ثبت‌شده؛ ادعای alpha واقعی ممنوع تا شاهد |
| ABC-B05 P0 BLOCKED | ۱۰ کنترل P04، PKI، client-cert PG، RLS، identity، replay، restore، JWT legacy 900/120 و SPIFFE (#87–91) | تمام کنترل‌ها جداگانه با failure injection در محیط مصوب؛ #63 هزینه/ops، #80 مالکیت، #81 gate، #82 injection، #84/85 security/SRE، #86 runner، #94 PQE؛ بدون cloud قبل از مجوز |
| ABC-B06 P0 BLOCKED | رضایت، حقوق داده، متخصص واقعی، Safari فیزیکی؛ #79/#217 | scope رضایت و withdrawal، محرومیت واقعی، نبود upload/store، واقعی بودن device، review مستقل و privacy؛ هیچ عکس شخصی بدون مجوز |
| ABC-B07 P1 BLOCKED | P10 payments/settlement، reporting، materials، campaign/messaging، engagement و قابلیت‌های باقیمانده فاقد پذیرش واقعی | ledger و idempotency، reconciliation و refunds، access و audit، ۱۸ capability با سناریوی E2E |
| ABC-B08 P1 RECORDED | 160 PR باز با پشته طولانی و شاخه‌های بدیل (از جمله #133 و #146/147) | dependency graph با base/head و قرارداد، review disposition برای هر PR؛ ادغام از ریشه به برگ فقط بعد از تایید؛ بدیلها preserve |
| ABC-B09 P0 UNKNOWN | آزمون سراسری adversarial برای browser/device/DB و safety، نشت protected، قطع و بازگشت، منابع، بار و مجوز | ماتریس مستقل ریسک و تست‌های منفی در محیط مجاز؛ ثبت صریح NOT_RUN |
تست B01 اثبات رفتار کاندیدا در fixture است، نه وقوع نشت عکس یا حمله واقعی. ۳۸ تست سبز موجود شکست probe را پوشش نداده‌اند. فهرست همه یافته‌های قابل دسترس این ممیزی است نه اثبات بی‌باگی یا بازبینی خط‌به‌خط ۱۴۵۱ entry.

## ۴. توالی اجرای مصوب‌محور
| مرحله / اولویت | کار اجرا و ترتیب | خروجی و gate / مسئول |
|---|---|---|
| A0 P0 | فریز main/#218، export فهرست PR، تطبیق v1.2 با همه requirements، schema و risk؛ تعیین یک chain بدون ادغام | disposition per PR، مسیر rollback، تعیین صاحب تصمیم؛ Architect/Owner |
| A1 P0 | B01 تست قرمز سپس اصلاح کنترل deadline، مرور cancel/consent؛ baseline 38/38 + probe؛ B02–04 برنامه آزمون فیزیکی بدون ادعای آماده بودن تجهیزات | شاهد دقیق SHA؛ رفع B01؛ کیفیت NO-GO باقی تا پذیرش؛ Privacy/QA/Imaging |
| A2 P0 | P04: ورود فقط از #117 / readiness؛ هزینه و ownership، PKI و trust boundaries، DB/RLS، JWT/SPIFFE، replay/resume، backup restore، ML runner، independent security/SRE/PQE | هر ۱۰ گیت با receipt واقعی، fail injection، restore drill؛ Security/SRE/Owner؛ عدم عبور با mock |
| A3 P1 | P03 UX با journey مصوب، قرارداد P05/P06 و تمرین offline P07 محدود؛ verify consent/access/session، resume/handoff، desktop/mobile/Safari؛ ساخت پروتکل non-person طبق v29 و holdout | آزمون UX، رسید آفلاین و دیوایس واقعی مجاز؛ تسلسل رسمی v1.2 محفوظ. Product/QA |
| A4 P0 | P07 actual visual acceptance: مرجع مستقل، E61/E64، نرخ false-protected/uncertain، آستانه هر case، عدم بازاستفاده holdout، H07 hair-only contour؛ پس از تأیید فیزیکی تازه review متخصص | independent blind evaluator/owner؛ تمام gateها یا NO-GO؛ preview فقط scope review |
| A5 P1 | P08 version/revision به approved preview و P09 feasibility/technical plan: policy rules، منع اقدام در نبود تأیید متخصص، provenance، contraindications، material constraints و sandbox review | end-to-end آزمون deny/expiry/revision/version lineage؛ متخصص و QA؛ هیچ رزرو/فروش از صرف preview |
| A6 P1 | P10: بازیابی #154–174 و تست عملی نوبت، انتقال مجاز به سالن، inventory/materials، پرداخت/settlement، گزارش، campaign/engagement؛ RBAC/idempotency/reconcile؛ all 18 trace | staging واقعی مصوب، financial/ops acceptance؛ #160 HOLD تا evidence؛ Operations/Finance/Security |
| A7 P0 | P11 یکپارچه: ۱۹ موتور و ۱۱ service family، ۲۶ studio و ۲۰ req group؛ contract trace، بار/قطع شبکه/device، privacy، recoverability، E2E | coverage تک‌به‌تک؛ عدم gate skip؛ QA/SRE |
| A8 P0 | P12 pilot متخصص/مشتری با consent و independent review؛ cohort و device matrix؛ توقف در شکست یا protected leakage | sign-off مستقل/Owner؛ monitoring و rollback drill |
| A9 P0 | P13 A→B کامل، release candidate دقیق، launch checklist، support/on-call، restore و revoke؛ P14/15 تنها بعد | تمام پذیرش رسمی، نه درصد خیالی؛ Owner release decision |

## ۵. دستور شروع بعدی
فقط A0 و طراحی تست B01 از #218 و SHA بالا. پیش از تغییر کد: check تغییر SHA و base stack، فایل تست مصنوعی بدون عکس، گزارش expected deny/actual acceptance، تعیین الگوی safe deadline و rollback، سپس اجرای مستقل در branch مربوط؛ گزارش closure و PROMPT فاز بعد. نه ادغام، نه انتشار، نه تغییر معیار دیداری.
## قرارداد اجرا و کنترل تغییر
این سند یک دستورکار پیشنهادی ممیزی است؛ مصوبهٔ معماری، مجوز داده، پذیرش گیت یا انتشار نیست. اولویت P0=مانع امنیت/تمامیت/پذیرش؛ P1=مانع قابلیت یا کیفیت؛ P2=حاکمیت و نگهداری. وضعیت REPRODUCED یعنی نقص با پویش مستقل کوچک بازتولید شده؛ RECORDED یعنی شاهد مخزن؛ BLOCKED یعنی پیش‌نیاز مفقود؛ UNKNOWN یعنی آزمون انجام نشده. PASS فقط برای همان آزمون، محیط و SHA مجاز است.
- قبل از هر مرحله: SHA مبنا و زنجیرهٔ PR، قرارداد نیازمندی، دامنه، ریسک، تست قرمز و نقطهٔ بازیابی ثبت شود؛ مرحلهٔ موازی فقط در مرز مصوب.
- پس از هر مرحله: diff کوچک و ریشه‌ای، تست مثبت و منفی، خروجی ماشین‌خوان (شناسه، expected/actual، SHA، ابزار/نسخه، زمان، وضعیت و محدودیت)، بررسی مستقل طبق مقررات خود پروژه، گزارش تصمیم و rollback مستند. تغییر وضعیت فقط با شواهد؛ هیچ ادغام/انتشار/هزینه/دادهٔ واقعی بدون مجوزهای لازم.
- اگر گیت شکست خورد، توقف در همان مرحله؛ عدم جایگزینی با fixture یا آمار کلی؛ بازگشت به SHA قابل بازیابی بدون حذف تاریخچه. مسئولیت‌ها در جدول نقش‌اند، نه انتصاب اشخاص. تاریخ اجرا تابع دسترسی و گیت است، نه وعده.

## پیوست A: فهرست کامل ۱۶۰ PR باز زمان ممیزی (snapshot؛ نه توصیه به merge)
هر ردیف باید در A0 به ACCEPTED/KEEP/REVIEW/SUPERSEDED-with-lineage/BLOCKED طبقه‌بندی شود. شماره کوتاه SHA برای فهرست است؛ قبل از کار full SHA را از PR بازیابی کن.
| PR | head prefix | base | وضع | عنوان |
|---|---|---|---|---|
| #21 | `3f36b6610cec` | `main` | draft | Phase 03: tested salon UX prototype and design-system review candidate |
| #23 | `df462b20e180` | `main` | draft | Phase 04: OIDC/PostgreSQL, durable events and private staging package (draft) |
| #29 | `34f1370557a0` | `foundation/phase-04-runtime-20261029` | draft | ENG-01: deterministic 102-edge workflow, durable checkpoint and typed command gateway (draft) |
| #31 | `e9e5ad1c42a7` | `engine/eng01-durable-orchestration-20261029` | draft | ENG01 atomic commands + offline ENG02→ENG03→ENG04/05→ENG06 synthetic chain (draft) |
| #32 | `c73f98149f16` | `engine/eng01-06-offline-vertical-20261029` | draft | ENG01↔ENG02: signed workload IAM, dedicated PG role and atomic ANSWER_RECORDED outbox (draft) |
| #33 | `379c1219c96f` | `security/eng01-eng02-workload-outbox-20261029` | draft | ENG01/14: answer-event worker, privileged policy broker, ENG03 handoff and safe resume denial (draft) |
| #34 | `1c59f81aac75` | `engine/eng01-answer-consumer-eng14-20261029` | draft | ENG03 durable Claim/Lease/ACK → source-bound synthetic ENG04/05/06 pipeline (Draft) |
| #35 | `1bc68de9ce40` | `engine/eng03-durable-pipeline-20261029` | draft | Security: per-consumer PostgreSQL login and strict ENG03/analysis workload authorization (Draft) |
| #36 | `489dcf4df999` | `security/eng03-consumer-bound-db-login-20261029` | draft | ENG14 SQL state gate, mTLS-bound workload transport and isolated ENG04–06 executors (CI-tested draft) |
| #38 | `cc5a4898a627` | `security/eng14-workload-mtls-engine-isolation-20261030` | draft | ENG14: deny forged session INSERT and direct app version mutation (draft) |
| #39 | `416c6f828c17` | `security/eng14-session-create-gate-20261030` | draft | ENG01 atomic creation broker, ENG14 specialist gates and managed private-engine rollout preparation (draft) |
| #40 | `b54b85625ccc` | `security/eng01-session-broker-identity-policy-20261030` | draft | ENG01/14: unified managed workload gate and service identity hardening (draft) |
| #41 | `345bfce39df3` | `security/eng14-managed-identity-unification-20261030` | draft | Phase04: independent 3-process mTLS E2E and controlled release attestation (draft) |
| #42 | `c223e8a19487` | `security/phase04-pki-e2e-signoff-gates-20261030` | draft | P04: mutual TLS private API admission and non-public deployment blueprint (draft) |
| #44 | `32c99ddec109` | `security/p04-api-mutual-tls-and-readiness-gates-20261030` | draft | EDOC-01: ten mandatory completion gates for seven ABC engines and execution roadmap |
| #46 | `1e2d2f50423d` | `docs/abc-engine-quality-gates-20261030` | draft | ABC v2: fix ENG04/05/06 roles, typed contracts, isolation and AI Studio |
| #47 | `325a53c6538f` | `architecture/abc-v2-engine-ports-studio-20261030` | draft | ENG04/05/06 v2: bounded executable engines, evidence-gated decisions and independent local processes |
| #49 | `675a627ba94d` | `implementation/eng04-05-06-v2-bounded-runtime-20261030` | draft | ABC: ENG04 decoded-pixel visual QA, ENG05 signed knowledge, ENG06 verified SOP gates |
| #50 | `75bad1674cd3` | `feature/eng04-real-pixel-qa-eng05-signed-knowledge-eng06-sop-20261030` | draft | P04: atomic distributed JWT anti-replay and managed database identity hardening |
| #51 | `c9ca27f7b7cb` | `security/p04-distributed-replay-managed-db-v2-gate-20261030` | draft | P04 infrastructure: private-only deployment candidate, external cert-verified PostgreSQL and operator cost gates |
| #52 | `66a386dc496c` | `infra/p04-private-commissioning-verified-pg-20261030` | draft | ABC W0: canonical 19-engine ownership, 17-stage handoffs and deny-first workflow validation |
| #54 | `9fda1376eef5` | `architecture/abc-19-engine-canonical-registry-workflow-20261030` | draft | ABC W0: guarded v2-to-19 semantic adapters preserving immutable source ports |
| #55 | `920685e86029` | `architecture/abc-v2-to-19-strict-adapters-20261030` | draft | ABC W0/W2: authenticated 19-engine handoff and consent-fenced PostgreSQL inbox |
| #56 | `3c4f978288d4` | `implementation/abc19-authenticated-handoff-inbox-20261030` | draft | ABC ENG05: durable synthetic Claim/Lease/ACK worker, versioned result and blocked ENG06 Outbox |
| #57 | `2696b5fb8abc` | `implementation/eng05-review-worker-lease-outbox-20261030` | draft | ABC W0: 19-engine interface matrix, ADR-ENG-004 and unsigned architecture freeze gates |
| #59 | `4f16c85906a5` | `architecture/w0-contract-freeze-gates-20261031` | draft | ABC W1/W2: fail-closed ENG02 pre-capture consent preflight and negative PostgreSQL tests |
| #61 | `0a4bee7b32f5` | `implementation/w1w2-precapture-policy-and-private-readiness-20261031` | draft | ABC W2: independent ENG06 synthetic review Worker with provenance, lease/ACK and deny-first output |
| #62 | `a7d6ae363df2` | `implementation/w2-eng06-isolated-review-worker-20261031` | draft | ABC W1: isolated engine trust roster, private commissioning evidence and ADR003/004 security blockers |
| #64 | `ccd31df6eb7f` | `security/w1-private-trust-adr-review-gates-20261031` | draft | ABC W1: separate ENG04/ENG05 database identities, ENG05 review broker RLS and cross-engine denial |
| #65 | `7abd46447f44` | `implementation/w1-engine04-05-db-identity-isolation-20261031` | draft | ABC W1: independent ENG04 synthetic evidence worker, traceable BEAUTY_ANALYSIS_REPORT and held ENG05 review |
| #67 | `409e48210e01` | `implementation/w1-eng04-independent-evidence-worker-20261031` | draft | ABC W1: exact persisted ENG04 analysis to ENG05 mTLS/JWT durable review receipt (Issue #66) |
| #68 | `c80e6fdae948` | `implementation/w1-eng04-eng05-same-artifact-mtls-review-20261031` | draft | ABC W1: ENG05 isolated review worker consumes verified ENG04 queue with immutable lineage |
| #69 | `e99caf75136b` | `implementation/w1-eng05-verified-queue-worker-20261031` | draft | ABC W1: ENG05 versioned professional source governance, signed specialist qualification and conflict gate |
| #71 | `3e8c8924d263` | `implementation/w1-eng05-professional-source-governance-20261031` | draft | ABC ENG05: official EU hair-color source intake and externally pinned professional credential issuer |
| #72 | `1f976ba3b470` | `implementation/w1-eng05-external-authority-and-source-intake-20261031` | draft | ABC ENG05: first authentic TRGS 530 professional source case, immutable external signoff gates (no ENG06) |
| #73 | `0786bd738a2b` | `implementation/w1-eng05-trgs530-first-source-acceptance-20261031` | draft | ABC ENG05: actual official TRGS530 PDF byte attestation and current-version/legal-rights review boundaries |
| #74 | `6f8dac14eedb` | `implementation/w1-eng05-trgs530-first-source-acceptance-20261031` | draft | ABC ENG05: independently verify real TRGS 530 PDF bytes in CI without granting professional authority |
| #75 | `9fff1f1550d9` | `implementation/w1-eng05-trgs530-first-source-acceptance-20261031` | draft | ABC ENG05: TRGS530 live register and legal-rights evidence reconciliation, human-signoff outreach |
| #76 | `01410e4f5653` | `implementation/w1-eng05-trgs530-first-source-acceptance-20261031` | draft | ABC ENG05: TRGS530 offline raw-byte SHA evidence pipeline and independent rights/specialist signoff |
| #77 | `99d6f38ea61c` | `implementation/w1-eng05-trgs530-verified-fetch-evidence-20261031` | draft | ENG05: reconcile verified 0029 and offline observation ledger as append-only 0030 |
| #78 | `026e1fb17491` | `implementation/w1-eng05-proof-ledger-reconcile-20261101` | open | ENG05: independent external approval gate and adversarial acceptance contract |
| #88 | `f99109dfd4d2` | `implementation/w1-eng05-external-approval-gate-20261101` | draft | fix(A2 ADR005): reconcile JWT 120s trust contract with runtime and PG |
| #89 | `cfd57ecf29cd` | `audit/a2-adr005-jwt-ttl-20261106` | draft | security(A2): isolate gateway vs engine SPIFFE identities and survive denied TLS peers |
| #90 | `f4c380ccd98d` | `audit/a2-spiffe-boundary-isolation-20261110` | draft | audit(A2): rebaseline candidate SHA, fail-closed validation and ADR005 security findings |
| #91 | `e16b8dbcde1a` | `audit/a2-evidence-rebaseline-candidate-20261110` | draft | security(A2): hard-deny staging API legacy DB and unauthorized startup |
| #93 | `eb701b172883` | `main` | open | ci: integrate pinned Project Quality Engine for ABC |
| #101 | `41dcc3aa102c` | `audit/a2-staging-api-hard-hold-20261110` | open | fix(studio): resolve Phase 04 accessibility findings |
| #102 | `90ef623a634a` | `fix/abc-94-phase04-studio-a11y` | open | audit: verify Phase 04 integration source provenance |
| #103 | `982b4171c19e` | `fix/abc-94-phase04-studio-a11y` | open | fix(phase04): address HTTP audit and loopback launcher findings |
| #104 | `fb70aa39bcc6` | `fix/phase04-http-pqe-20261118` | open | architecture: reconcile engine ownership and verify handoff review boundaries |
| #105 | `d910f92681e0` | `review/eng06-15-19-handoff-20261118` | draft | audit(abc): inventory Phase 04 engine ownership and evidence |
| #106 | `1f276e057c18` | `audit/phase04-ownership-inventory-20261202` | draft | audit(abc): add PostgreSQL synthetic acceptance evidence |
| #107 | `c427d7b6285e` | `audit/phase04-synthetic-acceptance-20261202` | draft | fix(abc): enforce A1 migration validation and verify physical ownership |
| #108 | `3b33e135fd4f` | `audit/phase04-a1-catalog-acceptance-20261202` | draft | audit(abc): reconcile A1.2 shared service ownership and runtime witnesses |
| #109 | `4819f5e24640` | `audit/phase04-a12-shared-bindings-20261203` | draft | audit(abc): reconcile proposed table ownership and A2 gate evidence |
| #110 | `65142fca2a11` | `audit/phase04-a1-a2-ownership-review-20261203` | draft | test(ABC): prove Phase 04 session recovery and document remaining exit criteria |
| #111 | `b4209cc72015` | `test/phase04-entry-recovery-20261203` | draft | test(ABC): verify consent-bound resume in an isolated Phase 04 candidate |
| #112 | `024a9dbb597a` | `test/phase04-consent-resume-proof-20261203` | draft | test(ABC): verify one correlated Issue #82 review lane and the ENG-06 hold |
| #113 | `c3e47f6bc79b` | `test/phase04-correlated-review-lane-20261203` | draft | test(ABC): verify ENG-06's blocked receipt on the same Issue #82 session |
| #114 | `32024ccb6b9d` | `test/phase04-correlated-eng06-blocked-20261203` | draft | audit(ABC): verify ENG-05 source against two official endpoints without promoting ENG-06 |
| #115 | `77e638ad5b8c` | `audit/phase04-two-official-source-review-20261203` | draft | test(abc): measure local Phase 04 contention and restore invariants |
| #116 | `36db06a88ae4` | `test/phase04-loopback-performance-restore-20261203` | draft | test(abc): verify signed consultation entry through ENG06 crash recovery |
| #117 | `23766e0f5da3` | `test/phase04-signed-entry-crash-recovery-20261204` | draft | test(abc): rehearse controlled ENG06 dead-letter re-drive on PostgreSQL |
| #118 | `73e14709224e` | `test/phase04-controlled-redrive-20261204` | draft | feat(abc): adapt offline consultation and stop when the goal is unclear |
| #119 | `7abbbebab93f` | `feat/phase05-offline-adaptive-consultation-20261204` | draft | feat(abc): record audited goal clarification and safely continue offline |
| #120 | `d57cdfcc3533` | `feat/phase05-audited-goal-clarification-20261204` | draft | feat(abc): preserve consultation contradictions and block unsafe continuation |
| #121 | `dd5b482cfa98` | `feat/phase05-contradiction-review-20261204` | draft | test(abc): exercise six consultation archetypes and prepare pilot review |
| #122 | `e35f858ba62c` | `test/phase05-pq06-pilot-review-20261204` | draft | feat(abc): deliver offline Persian walkthrough for haircut pilot review |
| #123 | `04ddb7e192a6` | `feat/phase05-offline-haircut-pilot-20261204` | draft | review(abc): simulate specialist X and clarify haircut preview safeguards |
| #124 | `d5f40eff1c05` | `review/phase05-simulated-specialist-x-20261204` | draft | feat(abc): export and verify offline pilot review receipts |
| #125 | `7e7eb271ce02` | `review/phase05-consolidated-offline-20261204` | draft | feat(abc): report missing evidence in the offline Phase 06 review |
| #126 | `02c97c33ff14` | `test/phase04-controlled-redrive-20261204` | draft | review(abc): consolidate Phase 05 offline work into one acceptance candidate |
| #127 | `448bd5ba0e62` | `feat/phase06-offline-evidence-readiness-20261204` | draft | feat(abc): add source-traceable offline men's haircut consultation pilot |
| #130 | `b24981eb9521` | `main` | open | docs(abc): record initial offline review and Phase 03 exit evidence |
| #131 | `295e52e29eaf` | `feat/phase06-haircut-knowledge-pilot-20261204` | draft | feat(abc): redesign the offline haircut consultation for salon UX |
| #133 | `986421c888c2` | `design/phase-03-studio-20261029` | draft | feat(abc): implement the reference-led salon home and visual studio review |
| #134 | `d05b2b8606c0` | `review/phase05-consolidated-offline-20261204` | draft | test(abc): prove local haircut checkpoint resume across processes |
| #135 | `141253d440d3` | `test/abc-haircut-durable-resume-20261205` | draft | test(abc): verify one correlated #82 lane and worker-downtime recovery |
| #136 | `42b8e150d10c` | `test/abc-issue82-correlated-restart-20261205` | draft | review(abc): reconcile engine ownership and handoffs for issue #80 |
| #137 | `3083cb1d2436` | `feat/phase06-haircut-knowledge-pilot-20261204` | draft | review(abc): verify haircut source provenance and record launch progress |
| #138 | `0f2ec06c729a` | `review/abc-haircut-source-rights-and-progress-20261205` | draft | review(abc): prepare version-bound specialist and source-rights intake |
| #139 | `bd3f8c3dd30d` | `review/abc-haircut-specialist-review-intake-20261205` | draft | test(abc): replay the Phase 06 abstention before LookSpec |
| #140 | `8865c447ff64` | `test/abc-phase06-offline-decision-trace-20261205` | draft | test(abc): rehearse Phase 07 visual input and revocation with synthetic grids |
| #141 | `dbda79e88aca` | `test/abc-phase07-synthetic-media-intake-20261205` | draft | test(abc): enforce the Phase 07 hard pixel lock with offline fixtures |
| #142 | `5010aa805a04` | `test/abc-phase07-locked-pixels-20261205` | draft | test(abc): verify Phase 07 inward feathering without pixel leakage |
| #143 | `00c6dc38b83f` | `test/abc-phase07-soft-edge-20261205` | draft | test(abc): compare hard and soft edges over irregular synthetic hairlines |
| #144 | `3d4d4c575cac` | `test/abc-phase07-hairline-proxies-20261205` | draft | test(abc): integrate offline visual consent, compositing and pixel QA |
| #145 | `bc0a494cd146` | `test/abc-phase07-visual-fixture-flow-20261205` | draft | test(abc): rehearse Phase 08 immutable look history and selection lock |
| #146 | `28d44bf5f587` | `test/abc-phase08-offline-look-history-20261205` | draft | test(abc): preserve accepted edits in selective Phase 08 refinement |
| #147 | `8518a6c5ffee` | `design/abc-reference-studio-workspace-20261205` | draft | test(abc): rehearse all three Phase 08 studio refinement scenarios |
| #148 | `dc540476f907` | `test/abc-phase08-studio-refinement-rehearsal-20261205` | draft | test(abc): recover the accepted studio revision after interruption |
| #149 | `08b24b0f7431` | `test/abc-phase08-studio-recovery-20261206` | draft | test(abc): preserve a selected studio look across recovery |
| #150 | `56e601d550b8` | `test/abc-phase08-selective-refinement-20261205` | draft | test(abc): verify Phase 09 preflight rejects unauthorized planning |
| #151 | `70a8d6c5f6dc` | `test/abc-phase09-plan-preflight-20261206` | draft | test(abc): bind a fictional consultation to its locked look session |
| #152 | `b189c5584ec1` | `test/abc-phase09-bound-fixture-session-20261206` | draft | test(abc): verify versioned fixture SOP and salon prerequisite checks |
| #153 | `beff1d69af26` | `test/abc-phase09-fixture-prerequisites-20261206` | draft | test(abc): close the Phase 09 synthetic specialist review lifecycle |
| #154 | `431725aed4e8` | `test/abc-phase09-review-lifecycle-closure-20261206` | draft | test(abc): complete the synthetic Salon OS scheduling core |
| #156 | `dd5c4c086400` | `test/abc-phase10-synthetic-salon-core-20261206` | draft | test(abc): prove receipt-linked booking analytics |
| #157 | `87c7601114fb` | `test/abc-phase10-booking-metric-20261206` | draft | test(abc): complete the offline ENG-19 internal action rehearsal |
| #158 | `5a38ed38b738` | `test/abc-phase10-internal-action-rehearsal-20261206` | draft | test(abc): complete offline sale, stock, and reversal rehearsal |
| #159 | `d4cbd7099865` | `test/abc-phase10-fixture-commerce-20261206` | draft | test(abc): connect the offline Tehran visit, invoice and reporting flow |
| #160 | `a63d5bae0496` | `test/abc-phase10-visit-invoice-20261206` | draft | test(abc): rehearse scoped salon operations and record Phase 10 exit HOLD |
| #161 | `d0118246bed5` | `test/abc-phase10-operations-exit-review-20261206` | draft | test(abc): integrate one Phase 10 fixture candidate without opening the release gate |
| #162 | `93fd4d43a099` | `test/abc-phase10-integrated-fixture-candidate-20261206` | draft | test(abc): rehearse three remaining Phase 10 workflow gaps offline |
| #163 | `5edf42c118c4` | `test/abc-phase10-exit-paths-rehearsal-20261206` | draft | test(abc): verify the existing product UI against the Phase 10 fixture services |
| #164 | `0760956287e5` | `test/abc-phase10-product-acceptance-20261206` | draft | docs(abc): prepare the private Phase 10 decision and acceptance packet |
| #165 | `2097c9ddbe99` | `docs/abc-phase10-private-acceptance-decision-20261206` | draft | docs(abc): price and gate the Frankfurt synthetic staging option |
| #166 | `d463091a0637` | `test/abc-phase10-product-acceptance-20261206` | draft | feat(abc): build the durable Salon OS appointment API |
| #167 | `366e1a12aee1` | `feat/abc-salon-appointment-core-20261206` | draft | ABC-L10-01 · Connect the salon calendar to the appointment API |
| #168 | `7dd2539eb0f0` | `feat/abc-salon-calendar-workspace-20261206` | draft | ABC-L10-01 · Show scoped appointments in the branch calendar |
| #169 | `49a6bd710f22` | `feat/abc-salon-branch-agenda-20261206` | draft | ABC-L10-01 · Book from eligible choices in the salon calendar |
| #170 | `a079cea01bf0` | `feat/abc-salon-booking-choices-20261206` | draft | ABC-L10-01 · Connect scoped customer records and booking history |
| #171 | `f1884f431ba0` | `feat/abc-salon-client-records-20261206` | draft | ABC-L10-01 · Register and book a new customer from the calendar |
| #172 | `48cf3092e891` | `feat/abc-salon-client-registration-20261206` | draft | ABC-L10-01 · Open an in-salon consultation from the assigned appointment |
| #173 | `b144b3b1aee5` | `feat/abc-salon-appointment-consult-20261207` | draft | ABC-L10-01 · Validate synthetic consent separately by session and purpose |
| #174 | `2af6998680ab` | `feat/abc-synthetic-consent-lab-20261207` | draft | ABC-L10-01 · Check independent consent in the canonical consultation path |
| #175 | `57537d3d1089` | `feat/abc-canonical-consent-preview-20261207` | draft | ABC-L07-01 · Validate built-in capture quality and the retake path |
| #176 | `ce215fce948a` | `feat/abc-synthetic-capture-quality-20261207` | draft | ABC-L07-01 · Preserve and recover the approved synthetic original |
| #177 | `f8b711377303` | `feat/abc-synthetic-original-custody-20261207` | draft | ABC-L07-01 · Store separate private previews with independent consent |
| #178 | `c050d30f0d86` | `feat/abc-synthetic-private-preview-20261207` | draft | ABC-L07-02 · Qualify the integrated local Studio core before Phase 8 |
| #179 | `1d5be4cc10f9` | `feat/abc-local-studio-core-20261207` | draft | ABC-L07-03: synthetic visual qualification and Phase 07 review evidence |
| #180 | `b9b081c7f61b` | `test/abc-phase07-studio-qualification-20261207` | draft | ABC Stage 07: offline iPhone test pack 0.1.0 |
| #181 | `4d018741e0fe` | `test/abc-phase07-offline-device-20261207` | draft | ABC Stage 07: run the offline probe from a direct Safari address |
| #182 | `65b01aea8e55` | `test/abc-phase07-direct-safari-20261207` | draft | ABC-L07-03: representative visual review protocol and metadata-only preflight |
| #183 | `4d0cd5d4c680` | `test/abc-phase07-representative-review-20261207` | draft | ABC-L07-02: local guided hair color candidate with independent synthetic QA |
| #184 | `2b6313e823b2` | `test/abc-phase07-guided-color-20261207` | draft | ABC-L07-02: stop guided color when the independent boundary conflicts |
| #185 | `cd594088ae1b` | `test/abc-phase07-guided-boundary-20261207` | draft | ABC Phase 07: browser-local guided color with exact Python parity |
| #186 | `249f19f4d2b3` | `test/abc-phase07-live-device-color-20261207` | draft | ABC Phase 07: private trial intake checks and source decision |
| #187 | `dae9c2aad7f8` | `test/abc-phase07-private-intake-20261207` | draft | ABC Phase 07: volunteer invitation draft, consent draft and private first-sample runbook |
| #188 | `213dc7a16ef5` | `docs/abc-phase07-volunteer-draft-20261207` | draft | ABC Phase 07: synthetic no-upload privacy and temporary-memory cleanup rehearsal |
| #189 | `503db3aba61e` | `test/abc-phase07-private-device-rehearsal-20261207` | draft | ABC Phase 07: loopback-only private file-selection development adapter |
| #190 | `0649d6820c8b` | `test/abc-phase07-loopback-file-adapter-20261207` | draft | Phase 07: bundle the private synthetic iPhone test app |
| #191 | `36b4b97b28ef` | `test/abc-phase07-native-ios-probe-20261207` | draft | Show the offline synthetic color trial inside ABC Studio |
| #192 | `bcd4627b4d86` | `feat/abc-phase07-studio-safari-20261207` | draft | Add photoreal fictional color comparison to the Safari Studio |
| #193 | `796bf7bf937d` | `feat/abc-studio-portrait-fixture-20261207` | draft | Refine the fictional hair retint and full-frame comparison in Safari |
| #194 | `55117a663172` | `feat/abc-studio-portrait-refinement-20261207` | draft | Qualify both Studio palettes on three distinct synthetic hair shapes |
| #195 | `d12cb6b1c6b1` | `feat/abc-studio-synthetic-hair-cohort-20261207` | draft | Correct the two rejected Studio previews and add a visual seam gate |
| #196 | `86fc40815d6b` | `feat/abc-studio-salon-preview-quality-20261207` | draft | Record Phase 07 Studio image-quality acceptance evidence |
| #197 | `e0e195e429e3` | `docs/abc-l07-image-quality-closure-20261207` | draft | Make the light-hair ash preview visible and even without affecting other looks |
| #198 | `83dec37b9137` | `feat/abc-l07-light-ash-evenness-20261207` | draft | ABC L07: repair the synthetic Safari test startup |
| #199 | `aa9a49ea14b8` | `fix/abc-l07-safari-bundle-boot-20261207` | draft | ABC L07: preserve a natural ash transition through the tips |
| #200 | `cf51ad2ccef2` | `fix/abc-l07-light-ash-terminal-warmth-20261207` | draft | ABC L07: recover lower-strand coverage without raising ash intensity |
| #201 | `246d20b49fb2` | `fix/abc-l07-light-ash-terminal-matte-20261207` | draft | ABC L07: render light ash continuously across crown, sides and ends |
| #202 | `e75130fea863` | `feat/abc-l07-whole-hair-ash-20261207` | draft | ABC L07: shape-independent natural ash engine and synthetic benchmark |
| #203 | `059ca5021612` | `feat/abc-l07-general-ash-image-engine-20261207` | draft | ABC L07: qualify offline hair segmentation and trace color, cut, and makeup |
| #204 | `0df6c65c7194` | `feat/abc-l07-local-segmentation-plan-20261207` | draft | ABC L07: enforce independently reviewed locks and test actual predictions |
| #205 | `c774145542ba` | `feat/abc-l07-independent-hair-lock-20261207` | draft | ABC L07: acquire frame-bound reviewed locks with verified geometry |
| #206 | `c55f6ebff81b` | `feat/abc-l07-reviewed-lock-acquisition-20261207` | draft | ABC L07: package a private offline device-quality check |
| #207 | `59480573467f` | `feat/abc-l07-device-quality-gate-20261207` | draft | ABC L07: run live local hair segmentation with a separate appearance review |
| #208 | `9ce4600e489b` | `feat/abc-l07-live-iphone-inference-20261207` | draft | ABC L07: evaluate adaptive ash without widening the reviewed boundary |
| #209 | `e0c86a3dd253` | `feat/abc-l07-ash-appearance-gate-20261207` | draft | ABC-L07: score whole-hair ash preview by region without widening locks |
| #210 | `fd649abcdaa4` | `feat/abc-l07-ash-regional-qa-20261207` | draft | ABC-L07: recover ash coverage inside the reviewed transition band |
| #211 | `6028493c172c` | `feat/abc-l07-ash-transition-refinement-20261208` | draft | ABC-L07: enforce strict synthetic contour robustness before promotion |
| #212 | `8a47925f6ba6` | `feat/abc-l07-ash-robustness-20261208` | draft | ABC-L07: witness fine strand/skin isolation and pinpoint the single-frame limit |
| #213 | `529f91a25e27` | `feat/abc-l07-forehead-strand-witness-20261208` | draft | ABC-L07: test single-frame strand separation and withhold unsafe hints |
| #214 | `2dd195ded516` | `feat/abc-l07-single-frame-strand-candidate-20261208` | draft | ABC-L07: restrict strand hints to two bound semantic reviews |
| #215 | `206bf521bae3` | `feat/abc-l07-dual-semantic-review-20261208` | draft | ABC-L07: test a learned strand candidate on a source-disjoint holdout |
| #216 | `09a8bc898321` | `feat/abc-l07-heldout-strand-candidate-20261208` | draft | ABC-L07: source admission and external non-portrait controls |
| #217 | `74dabfb09bbb` | `feat/abc-l07-external-portrait-preflight-20261208` | draft | ABC-L07: prepare private forehead pilot and rehearse its evidence gates |
| #218 | `b7db1e9cef2d` | `feat/abc-l07-private-forehead-pilot-20261208` | draft | ABC L07  /  Private live camera frame and protected hair matte (release blocked) |
