# ABC Phase 04 ownership inventory, review candidate

Scope: ABC Issue #80, with evidence links to #81 and failure-injection work tracked in #82. Source: PR #104 head `fb70aa39bcc6e5cbd92d989aca6e06b7d4ae8a50`, tree `0c48e40b41c7c88e7528efa4c5b768c995fd27de`. Nothing in this packet changes runtime, frozen contracts, migrations, release policy, or customer authorization.

| Inventory | Count | Meaning |
| --- | ---: | --- |
| Canonical capability owners | 19 | Unique in proposed registry; not an approval of physical owners |
| Runtime Python files / migration files | 76 / 34 | Checked-in paths; SQL inventory is lexical, not a live catalog |
| Proposed workload identities | 7 | Not provisioned or independently attested |
| Design event types / HTTP operations | 25 / 41 | Declared coverage; 2 HTTP operations marked local harness only |
| Workflow edges | 16 | All remain specification-only in v3; 5 have indexed bounded evidence |
| Quarantined adapters / formal quality cells | 6 / 190 | All 6 disabled; unpromoted baseline shows 190 open cells |

The legacy ENG-06 technical planning module belongs to the ENG-15 review projection. The legacy ENG-19 review transport is not the canonical ENG-19 opportunity engine. The ENG-06 to ENG-07 edge has preflight only. ENG-04 to ENG-05 has bounded legacy durable receipt evidence. ENG-05 to ENG-06 synthetic tests do not prove automatic cross-engine dispatch. See [the scoped owner decision](https://github.com/abc-platform-org/abc-platform/issues/80#issuecomment-7003332321), [Foundation CI](https://github.com/abc-platform-org/abc-platform/actions/runs/44302271627) and [A2 scoped CI](https://github.com/abc-platform-org/abc-platform/actions/runs/44302271428) on the source SHA. A CI run link paired with a test source is a suite reference, not a new case-level attestation.

## Reproduce

```sh
python scripts/build_phase04_ownership_audit.py | cmp - governance/abc_phase04_ownership_inventory.v1.review.json
python -m unittest discover -s scripts -p test_phase04_ownership_audit.py
python scripts/validate_abc_19_engine_architecture.py
python scripts/validate_abc_v2_19_adapters.py
python scripts/validate_abc_engine_completion_audit.py
```

Inventory SHA-256: `4c9dea43c13e470b0d2a5f632d5b29f31fbbbc440408bf20cc38e96c3d639914`.

Fresh local run on the unchanged source runtime: 79 focused tests and 79 subtests passed, zero failures/skips. Coverage includes foundation, internal HTTP, pre-capture questions, canonical architecture, handoff review, owner hold, legacy quarantine, offline chain and Studio offline. This run did not start PostgreSQL or staging and is not the full Foundation/A2 suite. Four audit-generator tests also passed, including three fail-closed mutation cases.

## Remaining for Issue #80

1. Ratify the full registry and workflow separately from PR #104's limited decision. Resolve undeclared/shared physical bindings and assign evidenced ownership for each service, queue, event and API. Filename and SQL matches are discovery aids, not ownership.
2. Link exact-case CI and negative evidence in #81 for each relevant scope. Record missing evidence as open, not as a pass inferred from historical green jobs.
3. Reconcile non-routing transport naming and migration/rollback without modifying durable identifiers in this packet. Prove canonical chain with disposable tests under #82 and obtain independent operational and professional acceptance separately.
4. Keep ENG-07 dispatch, customer media, held staging and public release disabled. No adapter is promoted by this inventory.
