# Issue #82: correlated ENG-06 blocked review

**Verified:** an explicit disposable CI administrator seed can carry an
actual ENG-05 result from [PR #112](https://github.com/abc-platform-org/abc-platform/pull/112)'s
correlated session into the isolated ENG-06 **negative review** worker. The
worker saves a hash-bound hold receipt with no recommendations. The normal
dispatch path remains disabled. No runtime, migration, credentials, review
authority, release flag, or production capability changes.

## What the new integration test proves

- The PostgreSQL fixture begins with four real ENG-02 answers and existing
  synthetic, non-media ENG-14 question decisions. The source flows through the
  existing ENG-03 ledger and independent ENG-04 and ENG-05 processes.
- Without a CI administrator seed, the independently spawned ENG-06 worker
  returns `NO_REVIEW_JOB`. The existing ENG-05 outbox is held. The seeding SQL
  binds the exact session, version, correlation, consumer, ACKed evidence,
  upstream bytes and digests. It is only test-fixture code.
- With that seed, the dedicated ENG-06 process stores
  `BLOCKED_PROFESSIONAL_SOURCE`. Its receipt independently matches the actual
  ENG-04 and ENG-05 hashes and the recorded ENG-06 output bytes. A second run
  finds no job; there are no approved candidates, downstream authorization or
  ENG-06/ENG-07 review-inbox rows.
- When consent is withdrawn after claim, or the same session advances to a
  newer paused checkpoint, commit is denied and no decision receipt exists.
  In every outcome the ENG-05 outbox stays `BLOCKED_PENDING_AUTHORITY`.

## Reproduce

Use the standard Foundation CI configuration, Python requirements and a
disposable loopback PostgreSQL 16 database named `abc_phase04_ci`. Apply all
migrations using the existing bootstrap. From `runtime/phase04`:

```sh
python -m unittest discover -s tests -p test_issue82_eng06_correlated_boundary.py -v
```

Require three executed cases and zero skips for this focused evidence.
The test guards the fixture DSNs and never uses client data, external advice,
a professional document, or paid APIs.

## What is still open

This demonstrates the **safe refusal** outcome, not a positive `GATE_P2_DECISION`
or automatic ENG-05 → ENG-06 handoff. A privileged test seed is not an ENG-01
dispatch decision. The positive gate still needs separately verified current
knowledge, specialist and rights evidence ([#79](https://github.com/abc-platform-org/abc-platform/issues/79)),
the exact architecture decision ([#80](https://github.com/abc-platform-org/abc-platform/issues/80)),
and the single authorized synthetic v3 graph with independent policy and
failure evidence ([#82](https://github.com/abc-platform-org/abc-platform/issues/82)).
ENG-07 remains preflight-only. Do not mark a P04 or A2 gate complete on this basis.
