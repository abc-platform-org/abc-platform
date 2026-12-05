# Phase 04 consent-bound checkpoint resume (isolated candidate)

This experiment follows [PR #110](https://github.com/abc-platform-org/abc-platform/pull/110)
and the frozen `PAUSED → CREATED` specialist edge in
[the consultation state machine](../../../../contracts/v1/state-machines.json).
It is deliberately **not** a runtime migration, workflow enablement, or architecture
approval. Nothing in the normal HTTP server, deployment, migration or CI loaders
imports this experiment. The baseline adapter still responds with
`resume_requires_eng14_and_verified_consent`.

## What the candidate exercises

- On a dedicated PostgreSQL 16 test database, a loopback HTTP adapter verifies an
  RSA-signed fixture OIDC identity. Existing session creation and pause are
  unchanged; the candidate handles only resume. It cannot use an arbitrary DSN
  or the normal database name.
- A database broker serializes operations on the exact session row. It takes
  locks on the specialist membership and matching consent before mutation.
  It rechecks qualification, tenant, branch, session, client, consent purpose,
  allowed workload, verification, status and validity, including on exact
  retry. The database trigger rechecks the candidate edge and rejects altered
  checkpoint/version or unrelated session fields. Other transitions still
  delegate to the unchanged baseline trigger function in this database.
- The successful state change and a consent-linked receipt commit together.
  A fresh checkpoint invalidates an older receipt; a withdrawn grant prevents
  retrieval of a prior receipt. The receipt creates no job or outbox event
  and authorizes no downstream execution.
- The candidate grants the local test app role execute on the narrow broker;
  direct session-state/receipt writes stay ungranted. The fixture database
  bootstrap has privileged custody: this is not physical managed PKI or proof
  of reviewed non-superuser function ownership. The fixture subject and
  AI_PROCESSING purpose are not approved for real customer flows.

## Reproduce

Create a fresh, empty **UTF-8, loopback-only** PostgreSQL 16 database named
`abc_phase04_resume_ci`. Use the repository's Foundation workflow fixture DSNs,
with the local port and database name replaced in all values. Never point this
experiment at existing or shared data. From the repository root, with Python
dependencies from `runtime/phase04/requirements.txt` installed:

```sh
export ABC_ENV=LOCAL_INTEGRATION_ONLY
python runtime/phase04/tests/bootstrap_postgres.py
cd runtime/phase04
PYTHONPATH=. python experiments/consent_resume/run_acceptance.py
```

The explicit test runner installs `fixture.sql` once; start with a new DB each
time. It must fail, not skip, if the test DB is absent or the scope is wrong.

## Exit boundaries

Eleven cases passed on PostgreSQL 16.2 after all 34 standard migrations:
positive resume and exact retry, stale versions/checkpoints, pending/expired
consent, wrong client/purpose, lost qualification, revoked-consent replay,
actual database lock ordering on simultaneous withdrawal, concurrent competing
intents, and the unchanged runtime hold. These are eleven named tests, not eleven
formal gate promotions. The experiments do not prove the full v3 chain, invalidation
in every downstream worker, managed workload identity, signed ownership or
independent approval. Before productionizing the candidate, require the exact-scope
architecture review in [#80](https://github.com/abc-platform-org/abc-platform/issues/80),
the correlated synthetic v3 test in [#82](https://github.com/abc-platform-org/abc-platform/issues/82),
and all separate Phase 04 acceptance evidence. ENG-07 remains preflight-only.

### Process handoff with committed answers

The two additional tests use the real PostgreSQL ENG-02 writer and the same
isolated consent broker. Use the Foundation fixture value for
`ABC_TEST_PG_ORCHESTRATOR_DSN`, substituting the disposable database and port.
One child process writes two answers and terminates, a fresh HTTP instance
resumes the paused session, and a different child process writes or is denied
the next answer. The test checks original answer IDs, aggregate versions,
receipts and outbox counts. The restored checkpoint alone is not a pass.
A withdrawn grant denies resume even after restart and a paused session
rejects a new answer. Neither the fixture OIDC issuer nor the synthetic
`hair-color` profile is a real haircut service.
