# Phase 04 synthetic acceptance rehearsal: #80, #81, #82

Tested PR #105 head `d910f92681e018800d0979448d273ef93044a150`, tree `301c70507f38c14438828ed84280339add9b192c`. This candidate changes evidence records only. It does not close the project, approve a canonical runtime, deploy anything, or grant release.

- Applied all 34 checked-in migrations to a new loopback-only PostgreSQL 16.2 instance using the repository bootstrap, repository-pinned runtime dependencies and disposable fixture identities.
- Read the actual resulting catalog: 57 tables, 13 project roles; 56 tables FORCE RLS. The one exception is the static review edge lookup `abc.eng19_review_edges`. Migration 0019 revokes direct grants for the runtime roles; this catalog observation is neither canonical ENG-19 ownership nor deployment audit.
- Executed six focused suites: **97 test cases and 65 subtests passed** in 66.46 s, with zero failures, errors or skips. Read the JSON for every named case; the JUnit total of 162 includes subtests, not 162 independently named cases.
- Prepared committed bridge rows, restarted the actual temporary PostgreSQL server, verified durable legacy/shadow rows and the release denial after restart, and cleaned the synthetic probe.
- Verified historical PR #104 CI jobs checked out simulated merge SHA `6d1affd16fdc151f6888c4cc3c30234faa8e5a89`. Its Git tree equals the PR #104 head tree `0c48e40b41c7c88e7528efa4c5b768c995fd27de`. The head event and actual checkout SHA are distinct; those historical jobs are not CI for PR #105.

## Boundary evidence

| Subject | Evidence | Still not established |
| --- | --- | --- |
| ENG-02→03→04 | Five child-process fixture tests, with blocked policy paths | One deployed canonical v3 chain |
| ENG-04→05 | Authenticated legacy TLS/PG review receipt | Canonical routing or real professional release |
| ENG-05→06 | Review-only durable receipt and isolated ENG-06 worker; no automatic dispatch | Canonical automatic handoff |
| ENG-06→07 | Denied blocked/review-only/unsupported version inputs | Any active ENG-07 dispatch |
| Crash/replay/restart | Crash/reclaim, DLQ, replay, consent/state guards, and PostgreSQL restart | Real managed identities, production recovery or independent SRE approval |

Case IDs, complete local catalog and hashes: [synthetic acceptance receipt](../../governance/abc_phase04_synthetic_acceptance.v1.review.json). Historical test-source evidence: [Foundation](https://github.com/abc-platform-org/abc-platform/actions/runs/44302271627/job/134794749553), [A2](https://github.com/abc-platform-org/abc-platform/actions/runs/44302271428).

## Reproduce on the tested commit

Create an isolated loopback PostgreSQL 16 test database, configure only the disposable DSNs from `.github/workflows/phase04-foundation.yml`, set `ABC_ENV=LOCAL_INTEGRATION_ONLY`, install `runtime/phase04/requirements.txt` and pytest, and run:

```sh
python runtime/phase04/tests/bootstrap_postgres.py
(cd runtime/phase04 && python -m pytest -q -ra --junitxml=/tmp/abc-focus.xml \
  tests/test_eng02_eng06_five_process_chain.py \
  tests/test_eng19_actual_mtls_handoff_pg.py \
  tests/test_a2_g06_durable_resilience.py \
  tests/test_a1_six_adapter_pg_migration.py \
  tests/test_a1_physical_catalog_and_shadow_rollback.py \
  tests/test_engine_handoff_ownership_review.py)
python runtime/phase04/tests/a1_postgres_restart_probe.py prepare
# Restart only that disposable server without changing the data dir or test DSNs.
python runtime/phase04/tests/a1_postgres_restart_probe.py verify
python runtime/phase04/tests/a1_postgres_restart_probe.py cleanup
```

The remaining work is case-level Gate acceptance, unresolved physical ownership review, and a full versioned canonical harness with independent authorization. [#80](https://github.com/abc-platform-org/abc-platform/issues/80), [#81](https://github.com/abc-platform-org/abc-platform/issues/81), [#82](https://github.com/abc-platform-org/abc-platform/issues/82) and external gates [#63](https://github.com/abc-platform-org/abc-platform/issues/63), [#79](https://github.com/abc-platform-org/abc-platform/issues/79), [#84](https://github.com/abc-platform-org/abc-platform/issues/84), and [#85](https://github.com/abc-platform-org/abc-platform/issues/85) are not closed by this rehearsal.
