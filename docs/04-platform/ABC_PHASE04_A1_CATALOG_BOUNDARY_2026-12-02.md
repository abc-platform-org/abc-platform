# ABC Phase 04: A1 physical binding reconciliation

Refs #80, #81, #82. Candidate stacked on PR #106 (`1f276e057c187a7eb55992bca0e9633d2939cae6`). This iteration fixes a validation defect and adds executable acceptance coverage. It does not change runtime, migrations, workflows, frozen contracts, release flags, or the authority rules.

## Engineering changes

- The A1 migration validator accidentally contained literal newline escapes in a comment, making the original sequence checks inert. It now checks contiguous IDs and the exact 0031 quarantine anchor, rejects missing, duplicated and reordered IDs, and retains quarantine enforcement even under `python -O`. A normal run produces the same report bytes as before.
- A read-only PostgreSQL acceptance suite verifies the proposed bindings against the catalog. For safety its DSN must name the disposable integration database on literal loopback and its connection starts read-only.
- Fixture catalog checks cover ten mapped tables, three distinct synthetic worker identities and their NOLOGIN groups/claim functions, pairwise broker separation, no direct legacy queue access, and all six disabled quarantine rows. The legacy edge lookup is expected not to enforce row-level security; restricted roles have no direct grants on it.

| Physical boundary | What was verified | What was not inferred |
|---|---|---|
| ENG-04 / 0023 | Dedicated fixture identity and own claim function | Managed service identity or production route |
| ENG-05 / 0020, 0022, 0025 | Own fixture worker uses `eng19_synthetic_*` and a legacy-named claim function | Those prefixes granting ENG-19 opportunity ownership or auto-dispatch to ENG-06 |
| ENG-06 / 0021 | Separate identity and worker queue | Automatic upstream admission or technical-plan ownership |
| Legacy review transport / 0019 | Review broker, no direct table authorization for the reviewed runtime roles | Canonical ENG-19 implementation or canonical v3 production chain |
| Quarantine / 0031 | 6 disabled rows and denied runtime table grants | Enabled adapters, migrated cutover, or authority |

The [machine-readable receipt](../../governance/abc_phase04_a1_catalog_boundary_evidence.v1.review.json) distinguishes all sixteen declared v3 edges from constrained synthetic/legacy witness types. Eleven edges lack an indexed runtime witness; none are promoted to canonical executable status.

## Run

From the tested source tree, run the static suite and verifier:

```sh
python -m unittest discover -s scripts -p test_a1_verify_adapter_runtime_bindings.py
python -O scripts/a1_verify_adapter_runtime_bindings.py
```

For the DB suite, configure **only disposable DSNs** following the repository Foundation workflow, bootstrap the ephemeral database, and use:

```sh
ABC_ENV=LOCAL_INTEGRATION_ONLY python runtime/phase04/tests/bootstrap_postgres.py
(cd runtime/phase04 && ABC_ENV=LOCAL_INTEGRATION_ONLY ABC_A1_REQUIRE_PG=1 \
  python -m pytest -q -ra tests/test_a1_catalog_binding_acceptance.py)
```

The focused and full local regression receipts record counted subtests separately from named test cases. Neither is CI, a browser acceptance run, a specialist review, or a provider attestation.

## Remaining disposition

- #80: broader registry, shared-service ownership, full DB/queue/API mappings and official architecture ratification remain open.
- #81: formal G01–G10 acceptance and independently reviewed scope remain open.
- #82: canonical v3 durable chain and all required fault coverage must be proven as a single authorized workflow. Existing five-process tests and authenticated legacy receipts do not satisfy this as a whole.
- Keep the ENG-07 operational route, customer data/media, paid infrastructure, and production release held until respective gates are satisfied.

## Parallel design-only verification

On [Phase 03 PR #100](https://github.com/abc-platform-org/abc-platform/pull/100) head `c666aa8bb7f3145e85f55bb7e2c3ad429cae4297`, product-contract validation, both generated HTML sync checks, and all 64 Node tests passed. All 5 headless Chromium tests also passed on that separate source tree, including responsive rendering, the synthetic shared/private journey, and access-role constraints. No physical iPhone/Safari or VoiceOver acceptance is claimed.

## Current frontend/backend release boundary

The contract validator still reports 41 public operations, two local-harness-only and 39 unimplemented; the readiness validator reports ten required Phase 04 gates unverified. Foundation evidence does not broaden the tested scope to the conceptual product workflow. Next authorized engineering step is to map remaining shared producer/consumer callsites and reviewed contract versions, then submit those exact bytes and the synthetic failure receipts for limited A1/A2 ratification before permitting any new canonical routing.

## Actual local results

- Focused A1/handoff/resilience rehearsal: 107 named tests and 82 subtests passed.
- All collected Phase 04 pytest tests with disposable PostgreSQL 16.2: 831 named tests and 678 subtests passed; no failure, error or skip. Two warnings were emitted by pre-existing negative tests using deliberately weak test keys.
- The final catalog test additionally pins the PostgreSQL host address as loopback. Its exact final bytes passed 4 named tests and 17 subtests separately. The receipt identifies the earlier catalog-test blob used for the combined runs. The final static verifier suite passed all 5 named tests including release-state mutations.
