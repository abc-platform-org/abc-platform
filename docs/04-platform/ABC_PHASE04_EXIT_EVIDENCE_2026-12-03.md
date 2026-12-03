# ABC Phase 04 exit evidence and remaining decisions

**Decision: HOLD (Phase 04 remains IN_PROGRESS).** This review is for the synthetic
foundation only. It is not architecture ratification, deployed readiness, approval
to handle client data, or authorization to dispatch to ENG-07. The baseline is
[PR #109](https://github.com/abc-platform-org/abc-platform/pull/109), commit
`4819f5e246402fc5a7f94797e02ca0ed7a4b538a`. No production implementation,
migration, release switch, or v1 contract was changed by this review.

## One session, one crash, one effect

The [new correlated integration test](../../runtime/phase04/tests/test_phase04_public_entry_recovery.py)
uses the actual loopback HTTP entry point, RSA-signed fixture OIDC, the PostgreSQL
application and worker roles, and two separately spawned worker processes:

1. An authenticated specialist creates a synthetic session and persists a pause.
2. A worker claims that exact session's creation event, commits one read-model
   projection, and exits before ACK. The test advances only that fixture's lease
   deadline; it does not wait for a production timeout or change runtime code.
3. A replacement worker processes the same event. PostgreSQL records two
   attempts and one ACK, one source event, and exactly one projection. The stale
   worker receipt is rejected.
4. A fresh HTTP server and store read the same paused session at the same
   version. Exact create and pause replays return the original receipts.
5. Anonymous and cross-tenant reads fail. A revoked member cannot fetch the
   session or retrieve prior receipts through replay. Capture is rejected and
   the explicit workflow-resume mutation stays blocked without an implemented
   transactional ENG-14 consent recheck. No photos or remote service calls.

Here **reconnect and read** of the stored session passed; **resume mutation** did
not become available. The negative assertion for resume is not a positive
acceptance test. The test protects a single internal read-model effect; it does
not prove exactly-once effects for arbitrary consumers. This run does not
replace #82's four canonical v3 transitions, managed PKI, or provider evidence.

## What still controls closure

The [master roadmap](../05-delivery/MASTER_ROADMAP_16_PHASES.md#phase-04--platform-foundation)
requires persist/resume, denied unauthorized access, and job replay/idempotency.
The [official readiness ledger](../../governance/phase04_readiness.v1.json) also
requires ten specific evidence and signoff gates. Local proof below does not
promote a single formal gate.

| Gate | Still required before closing |
|---|---|
| P04-01 Code and contracts | Exact-version ownership and graph decision in [#80](https://github.com/abc-platform-org/abc-platform/issues/80), positive guarded resume with transactional consent/policy and stale-output fencing, current-head CI, and independently reviewed merge of the code stack. The prior decision on PR #104 does not cover this stack. |
| P04-02 Infrastructure and cost | Explicit provider, private compute and DB plans, region, cap, billing and operator decision in [#63](https://github.com/abc-platform-org/abc-platform/issues/63). No provisioning is authorized. |
| P04-03 Managed PKI | External operator-issued CA and signing identity per workload; exact TLS identity, rotation and revocation proof, independently reviewed in [#84](https://github.com/abc-platform-org/abc-platform/issues/84). |
| P04-04 Physical PostgreSQL | Private certificate-authenticated physical logins and verified recovery/restore in the approved environment. Local PG credentials are fixtures. |
| P04-05 Workload cutover | Actual managed role binding, deployed RLS and consent revocation evidence. The fixture membership test is not deployed authority. |
| P04-06 Private engine deployment | Independently deployed services, verified no public ingress and independent restart/rollback, under [#85](https://github.com/abc-platform-org/abc-platform/issues/85). |
| P04-07 E2E resilience | One correlated canonical ENG-02 → 03 → 04 → 05 → 06 run under ENG-01 orchestration and independent ENG-14 in [#82](https://github.com/abc-platform-org/abc-platform/issues/82); current local replay does not satisfy managed acceptance. ENG-07 stays preflight-only. |
| P04-08 Professional, privacy and security | Real independent assessment and verified signatures, including the separate [#79](https://github.com/abc-platform-org/abc-platform/issues/79) release dependencies. |
| P04-09 Observability and performance | Measured latency, alert delivery, restore and rollback evidence against approved SLOs in the approved environment. |
| P04-10 Phase acceptance | Independent decision tied to exact source and deployed artifacts after the above; no presumed approval. |

Engineering sequence before any deployment: record the scope-specific #80
decision, implement and positively test the gated resume, then build and verify
the #82 canonical harness; reconcile case evidence in
[#81](https://github.com/abc-platform-org/abc-platform/issues/81).
External Security/SRE/professional reviews and any hosting approval remain
separate. Do not substitute public staging or a paid inference API.

### Reproduce the new local witness

From `runtime/phase04`, after bootstrapping **a disposable PostgreSQL 16**
with the repository's Foundation CI fixture configuration and runtime
dependencies, run:

```sh
: "${ABC_ENV:?must be LOCAL_INTEGRATION_ONLY}"
test "$ABC_ENV" = LOCAL_INTEGRATION_ONLY
: "${ABC_TEST_PG_ADMIN_DSN:?disposable fixture only}"
: "${ABC_TEST_PG_DSN:?disposable fixture only}"
: "${ABC_TEST_PG_WORKER_DSN:?disposable fixture only}"
python -m unittest discover -s tests -p 'test_phase04_public_entry_recovery.py' -v
```

The test is also discovered by the existing Foundation workflow when it runs
with provisioned test DSNs. No Actions dispatch or deployment is implied.

### Executed results

On Linux/Python 3.12.16 with PostgreSQL 16.2, all 34 migrations applied.
The new correlated case ran and passed both with the documented unittest
command against a fresh database and under pytest: zero failures and zero
skips. The readiness, architecture and quarantine validators still reported
10 unverified Phase 04 gates, zero completed canonical engines, and all six
legacy adapters unactivated. The case is development evidence, not CI or signoff.
