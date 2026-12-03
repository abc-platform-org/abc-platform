# ABC Phase 04 A1.2: shared-services source reconciliation

Refs #80, #81 and #82. This extends PR #107, baseline `c427d7b6285ee915d3f8fd044492762a5273a780`. This is a reproducible, source-level review, plus bounded fresh PostgreSQL evidence. It does not authorize deployment, formal gate closure, ENG-07 execution or customer release.

| Surface | Coverage | Boundary |
| --- | --- | --- |
| Foundation source | 76 Python paths, classified as shared source, registry reference, legacy compatibility, or package marker | Classification is not a process/deployment attestation and does not confer canonical ownership |
| Shared responsibilities | 10 provisional capability groupings with explicit coded paths and candidate engine relationships | Shared infrastructure is not an engine inferred from a filename |
| Public API | 41 exact method/path/operation IDs cross-checked against OpenAPI; two working local consultation routes, 39 not implemented | Five separate HTTP surface groups documented, including the pre-capture deny path and internal/Studio sandbox routes; none promotes the general API |
| Events | 25 event types; `SESSION_CREATED` and `ANSWER_RECORDED` have version, producer, consumer and PostgreSQL witness | 23 have no indexed producer-to-consumer witness in this scope, not a declaration that no code could exist elsewhere |
| Disposable catalog | 57 tables, 13 fixture roles, 34 migrations; six new shared SQL callsite mappings plus ten already reviewed table bindings | The other 41 table owners require semantic review; SQL creation trace is not business ownership |
| Canonical v3 graph | 16 dispositions; five bounded witnesses and eleven without indexed runtime witnesses | Zero edges promoted to canonical runtime verification; six adapters stay quarantined |

For ENG-02 → ENG-03 and ENG-03 → ENG-04, the evidence links identify durable bounded paths more precisely than the earlier generic five-process label. For ENG-04 → ENG-05, the receipt is authenticated but review-only. ENG-05 → ENG-06 has an earlier review-only receipt, not automatic dispatch. The ENG-06 → ENG-07 witness is contract preflight and rejection only.

## Verify

```sh
python scripts/build_phase04_shared_binding_map.py | cmp - governance/abc_phase04_shared_binding_map.v1.review.json
python -m unittest discover -s scripts -p test_phase04_shared_binding_map.py
python scripts/validate_abc_19_engine_architecture.py
python scripts/validate_abc_v2_19_adapters.py
python scripts/validate_phase04.py
```

- **7 map tests** passed with deterministic build and rejection of scope, event provenance, adapter or nonexistent-test drift.
- **122 focused runtime tests and 76 subtests** passed on the unchanged #107 runtime in PostgreSQL 16.2 disposable loopback; zero failure, error or skip; all 34 migrations bootstrapped. The [receipt](../../governance/abc_phase04_shared_binding_receipt.v1.review.json) separates fresh exact-case executions from the one indexed historical PR #106 witness. This was local, not a new GitHub Actions execution.
- [Machine-readable crosswalk](../../governance/abc_phase04_shared_binding_map.v1.review.json) keeps paths, line anchors, contract version/producer, ownership candidates and unresolved dispositions. Not a replacement for the formal gate ledger of #81.

## Still open

1. Resolve and ratify ambiguous physical owners, service-principal and deployment exit obligations under #80; keep proposals explicitly marked. Do not rename historical queues or promote the six adapters.
2. Attach accepted exact-version evidence and accountable reviewers to formal #81 gates. Local results inform them but do not sign them.
3. Under #82, run a single disposable multi-process canonical harness with all required edges, verified causation and negative cases. Split local tests and legacy receipts cannot be reclassified as that single harness. Keep ENG-07 dispatch/media disabled. Professional release (#79) and Security/SRE acceptance remain separate.
