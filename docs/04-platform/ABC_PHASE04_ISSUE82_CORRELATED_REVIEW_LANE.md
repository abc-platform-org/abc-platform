# Issue #82: correlated review lane and explicit ENG-06 hold

**Outcome:** one bounded, synthetic PostgreSQL review lane is now covered by
one reproducible test. **Issue #82 is not accepted.** This builds on
[PR #111](https://github.com/abc-platform-org/abc-platform/pull/111) without
loading that PR's separate resume experiment. No runtime, migration, public
API, ownership, adapter, spending, or deployment state changes.

| Edge | What the test actually proves | Not proved |
|---|---|---|
| ENG-02 → ENG-03 | Four synthetic answers, four real outbox events, four separately persisted ENG-14 question decisions and four ACKed ENG-03 source jobs all join on one session, scope, correlation and state-version sequence. The actual ENG-03 evidence hashes are recomputed. | Authorized v3 transport or GATE_P0 consent for media; the historical path is synthetic non-media only. ENG-01 is not a new independent v3 orchestrator. |
| ENG-03 → ENG-04 | A distinct ENG-04 process reads the four PostgreSQL ledger artifacts through the existing fixture worker. The test recomputes exactly the ENG-03 manifest stored by ENG-04, hashes ENG-04 output bytes and links both to ENG-05. | A canonical producer-owned new dispatch. The fixture provisions the ENG-04 job explicitly. |
| ENG-04 → ENG-05 | Existing local authenticated mTLS transport records the v3-shaped review envelope on the **same correlation ID**. A separate ENG-05 process consumes the exact persisted ENG-04 artifact and records an ACK/read-only review, with source and output hashes checked. | Externally managed issuer or approval; the transport's independent policy hooks use fixtures. The DB consent checks do not create professional authorization. |
| ENG-05 → ENG-06 | Exact knowledge bytes are hashed and bound to a held outbox entry; the v3 preflight rejects the next handoff without the policy reference, and neither an ENG-06 inbox nor a decision job exists for the session. | A positive signed/current-knowledge decision under GATE_P2, or any ENG-06 / ENG-07 execution. |

## Reproduce

From `runtime/phase04`, using a disposable PostgreSQL 16 database bootstrapped
by Foundation CI with its fixture DSNs and `ABC_ENV=LOCAL_INTEGRATION_ONLY`:

```sh
python -m unittest discover -s tests -p test_eng03_durable_pipeline.py \
  -k test_issue82_one_correlated_review_lane_and_eng06_hold -v
```

For acceptance evidence require **one test run, zero skips**. The test creates
synthetic records and two fixture child processes; it does not require model
APIs or professional-source ingestion. Operational acceptance continues in
[#80](https://github.com/abc-platform-org/abc-platform/issues/80) (versioned
contracts and owners), [#81](https://github.com/abc-platform-org/abc-platform/issues/81)
(evidence) and [#82](https://github.com/abc-platform-org/abc-platform/issues/82)
(full authorized synthetic chain and failure cases, only after ratification).
