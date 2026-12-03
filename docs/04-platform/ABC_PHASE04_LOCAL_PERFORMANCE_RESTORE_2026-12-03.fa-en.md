# ABC Phase 04 | خط مبنای بار و بازیابی محلی

در ۳ دسامبر ۲۰۲۶، روی مسیر واقعی HTTP محلی ABC، با دادهٔ مصنوعی و ۶
کارگر درخواست، **۵۵۲ درخواست برای ۲۴ جلسه** اجرا شد. ارسال مجدد هم‌زمان
جلسه یا رویداد اضافه ایجاد نکرد. پس از کپی و بازشدن دیتابیس بازیابی‌شده،
وضعیت توقف و پاسخ دقیق درخواست پیشین پابرجا بود. درخواست بدون هویت، از
مجموعهٔ دیگر، یا با همان کلید و محتوای تغییرکرده رد شد.

**Decision:** Development evidence for P04-09 only. Phase 04 remains
`IN_PROGRESS`, production `BLOCKED`. This is not a managed SLO, PostgreSQL
PITR, alert-delivery, load-approval, rollback, or live acceptance result.

## Observed run (Linux, Python 3.12.16, SQLite; milliseconds)

| Operation | Requests | p50 | p95 | p99 |
| --- | ---: | ---: | ---: | ---: |
| Concurrent create / exact replay | 192 | 3.749 | 22.006 | 84.506 |
| Concurrent pause / exact replay | 192 | 3.092 | 20.960 | 132.256 |
| Denied after restore (96 expected 401/404/409) | 96 | 0.990 | 2.088 | 3.160 |
| Fresh HTTP server: read after restore | 24 | 1.041 | 1.779 | 2.027 |
| Fresh HTTP server: create/pause replay after restore | 48 | 1.073 | 2.480 | 3.651 |

Each operation had eight requests per intent, including the original, along the
relevant concurrency lane. Nearest-rank percentiles measure from beginning of
each HTTP client call through response body receipt, not time waiting for a
client worker or provider production capacity. The recorded backup copy took
1.079 ms; it is not full outage RTO. Individual timings vary across reruns.

Before and after restore, database quick and foreign-key checks passed, and
inspection proved 24 distinct paused sessions at version 1, 24 canonical
`SESSION_CREATED` outbox rows, 48 audits (create and pause), 48 idempotency
receipts and zero fixture jobs. The restored API preserved create and pause
receipts as identical JSON response values, with changed replay
rejected. No customer records, model traffic, deployment, or charge.

## Reproduce (temporary fixture only)

```sh
cd runtime/phase04
python -m pip install -r requirements.txt
python -m experiments.loopback_recovery_baseline --sessions 24 --replays 8 --workers 6
python -m unittest discover -s tests -p test_loopback_recovery_baseline.py -v
```

No external endpoint or database is configurable in the harness. It starts
fresh loopback-only HTTP servers and uses temporary local SQLite files.
The official readiness ledger was not modified and still has all ten gates
open. Before Phase 04 can pass, use the separately approved managed topology
and conduct independently reviewed PostgreSQL restore/failure, alerts,
rollback and SLO runs; secure #80 architecture approval and #82 canonical
transition evidence. No mutation of production resume or dispatch was made.

## بازیابی PostgreSQL واقعی، آزمایشی و جدا از استقرار / Disposable PostgreSQL

همین مسیر را روی PostgreSQL 16.2 واقعی نیز آزمایش کردیم. همهٔ ۳۴ مهاجرت
اعمال شد، یک جلسه با هویت محلیِ امضاشده ایجاد و متوقف شد، بکاپ در یک
دیتابیس جدا بازیابی شد و هر شش بررسی HTTP روی دیتابیس بازیابی‌شده گذشت.

The finalized fixture run used a separately started loopback-only disposable
cluster and separate source and restore databases in that one cluster. A
custom-format `pg_dump` plus transactional `pg_restore` completed. The
restored least-privilege API returned the original paused session and both
original create/pause receipts, denied an anonymous read (401), denied a
cross-tenant read (404), and denied a cross-tenant replay (404). Both sides
had exactly one session, one create outbox event, one pause audit at version 1,
and two idempotency records. The two existing PG-only regression modules
also passed (11 tests, 30 subtests).

| PostgreSQL measurement | Observed |
| --- | ---: |
| Dump archive | 345,975 bytes |
| Dump command elapsed | 114.186 ms |
| Restore command elapsed | 216.231 ms |
| Audit SHA-256 | `2ed08f310c572ea01b07dffe981b5c2b20acf932c3f51c5735ec2f833c93e3ae` |

The hash identifies this run's disposable archive; random fixture identifiers
mean a fresh run has a different hash. The archive is not retained. This
compares runnable local PostgreSQL, but does not verify PITR, separate cluster
failover, certificate-authenticated managed deployment, alert delivery, SLO,
or production readiness. Time is command elapsed, not service RTO.

Reproduce separately in a non-root disposable Linux/Python 3.12 environment.
The experiment uses local loopback trust solely inside its throwaway cluster.
Never point it at another PostgreSQL server or carry real data into it.

```sh
cd runtime/phase04
python -m pip install -r requirements.txt
python -m pip install pgserver==0.1.4 pytest
python -m experiments.postgres_logical_restore
```
