# ABC فاز ۶ | بررسی آفلاینِ کفایت شواهد
این بررسی اولیه رسید ساختگی فاز ۵ را دوباره با پروفایل مبنا تطبیق می‌دهد.
تطابق فقط به معنی سازگاری رسید با دادهٔ آزمایشی است. اگر چیزی مثل
«مشاهدهٔ متخصص» در رسید شبیه‌سازی ثبت شده باشد، مشاهدهٔ واقعی به حساب نمی‌آید.
خروجی گزارش می‌دهد چه شواهدی کم است؛ هیچ توصیه یا اجازهٔ اجرا صادر نمی‌کند.

## Review boundary

The Phase 06 offline entry point accepts only completed synthetic haircut
receipts created by the Phase 05 pilot. It checks their exact local replay,
preserves their profile/receipt fingerprints, and distinguishes an applicable
missing input from a question intentionally skipped by the fixture path.
The report lists field names and their synthetic provenance, without copying
the selected values or accepting separate claimed approval input.

A consistent receipt still returns four missing conditions:
verified specialist observation, approved service profile, approved knowledge
source, and independent acceptance. A stale, reordered, unsafe, incomplete,
unsupported or tampered receipt cannot reach even that limited report.
The CLI rejects invalid or absent files without writing a verdict to stdout.
The Phase 05 receipt fingerprint is a reproducibility checksum, not an
identity credential or signature. This is not a production route or inference
engine and has no dependency on hosting, AI APIs, private records or photos.

## Reproduce from `runtime/phase04`

```sh
PYTHONPATH=. python -m unittest discover -s tests -p 'test_phase06_evidence_readiness.py' -v
python -m experiments.phase06_review.evidence_readiness /path/to/abc-haircut-synthetic-review.json
```

Exit 3 means a consistent synthetic receipt produced a blocked-readiness
report. Exit 2 means no report because the input was invalid, unsupported,
or absent. There is intentionally no authorized-success status. Neither Phase
06 acceptance nor the separately open Phase 04/05 signoffs are implied.
