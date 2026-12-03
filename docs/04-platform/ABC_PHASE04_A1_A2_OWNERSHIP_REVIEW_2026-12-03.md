# ABC Phase 04: A1.2 ownership and A2 evidence decision packet

Refs #80, #81 and #82. Stacked on #108 at `3b33e135fd4f9ac50157cecf9c5af1e9865d9947`. Evidence/tooling only; no runtime, migration, release control or workflow change. Proposed ownership is not approval.

## #80: physical and logical responsibility

All 57 fixture tables were matched to a freshly migrated, read-only PostgreSQL 16.2 catalog, including exact RLS/FORCE RLS flags and actual fixture database owner. Sixteen previous assignments are carried forward. The remaining **41 tables now have proposed capability responsibility**, creation-migration proof and representative code/SQL references. This is independent from SQL's database-owner field: a fixture server role is not a business-capability owner. Lexical anchors are not proof of runtime activation.

- Shared tenants/memberships, consent, consultation receipts, outbox-related evidence and identity/admission support remain foundation responsibilities.
- The ENG-02 answer store and ENG-03 job/proof store retain separate owners. The historical ENG04–06 job/result tables remain a **shared bounded pipeline**, not exclusive ENG-04 ownership. Dedicated fixture worker bindings for ENG-04, ENG-05 and ENG-06 are identified separately.
- ENG-05 professional-source records are review material under independent authority. A1 legacy/shadow rows remain quarantined. Nothing grants live adapter or ENG-07 routing.

[Machine-readable ownership and gate packet](../../governance/abc_phase04_ownership_gate_packet.v1.review.json). The recommendation is ready for exact-version architecture review under #80; formal approval, deployed principal/routing proof and cutover are not claimed.

## #81: per-gate evidence, not a promotion

Reconciled **80 rows** (G01–G10 across seven implemented-in-part engines plus legacy review transport). Recorded expected reviewer and missing proof per row, linked the earlier CI ledger and added **10 exact fresh named cases**. All 80 remain OPEN. The [fresh receipt](../../governance/abc_phase04_a1_a2_local_receipt.v1.review.json) records 34 migrations, **174 tests and 100 subtests** passed, no failure/error/skip, and SHA-256 hashes of the JUnit, console and read-only lab catalog. This is a new local execution on #108, not a new GitHub Actions run or a formal reviewer decision.

## #82: useful rehearsal, canonical acceptance blocked

The five-process synthetic chain, separate durable four-answer legacy chain, and ENG-07 preflight denials were actually rerun and passed. The two chains deliberately use different bounded fixture paths; they do **not** constitute one PostgreSQL-backed canonical v3 graph with authority at every transition. There is no canonical end-to-end result; preflight blocks acceptance because four required canonical transitions are unverified:
`02→03`, `03→04`, `04→05`, `05→06`.

After the #80 versioned contracts/owners are ratified, the #82 candidate must demonstrate all four transitions on one correlated synthetic session, with actual separate processes, disposable PostgreSQL, ENG-01 orchestration and independent ENG-14 decisions, case-level receipts, and fail-closed behavior for replay, revocation, version mismatch, retry/DLQ and recovery. ENG-07 remains preflight-only; independent professional, operational and security decisions remain separate.

## Reproduce the review packet

```sh
python scripts/build_phase04_ownership_gate_packet.py | cmp - governance/abc_phase04_ownership_gate_packet.v1.review.json
python -m unittest discover -s scripts -p test_phase04_ownership_gate_packet.py
python scripts/validate_abc_19_engine_architecture.py
python scripts/validate_abc_v2_19_adapters.py
```

All seven packet tests passed, including rejection when the fresh receipt has skips, wrong SHA, missing table or a previously OPEN gate was altered. Existing test/runtime source remains unchanged.
