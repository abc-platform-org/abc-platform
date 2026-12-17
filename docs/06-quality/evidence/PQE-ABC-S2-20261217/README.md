# ABC #222 — PQE Stage 2 execution (2026-12-17)
**Decision: CONDITIONAL / release BLOCKED.** This is a draft engineering candidate, stacked on #221 (parent 979c921f569374db11d8d420b0ddc0d7caaf7dfe). No change to formal acceptance ledger, frozen API contracts, production, customer data or owner hold (#63). PQE owner candidate: hypermindedd/Project-quallity-engine PR #5, eafe224dff8137eec0c69de8a1849dbbb5525770, itself pending CI/review. The command-only GO receipts apply to an explicitly scoped step, never the product.
## Red → green
- P03: 3/3 new hostile tests failed on the exact parent: discarded-session ABA (reset job ID), truthy non-boolean permission/qualification and private role, caller-mutated look projection. Fix in model: monotonic job ID, strict booleans, detached projection. Rebuild standalone review from existing source. 3/3 pass; all 67 P03 Node tests pass; deterministic build and 15-screen/64-requirement structural validation pass. No device/visual/privacy acceptance.
- P04: 1 new test failed on UTC offset normalization overflow (unhandled exception). The same test now passes against four requested/deadline boundary values with zero durable writes; all 13 typed ENG01 gateway tests pass; related focused suite 98 passed, 4 skipped (see log). Remediation is at command parsing boundary, not per caller. PostgreSQL continuation/resume authorization is still externally unverified/held.
- Historical audits: initial shallow clone failed to resolve old actual Git objects. Restored exact referenced objects and complete ancestry using verified TLS. 18 ownership/binding tests pass. Exact original historical audit head 982b4171c19e4ab538818072da8074c9ef0aee41 verifies 17 original locks. Current-candidate invocation fails closed (source differs/is dirty during run), by design. Do NOT transfer historical pass or edit historical locks to make current code green. Fresh independent rebaseline remains required.
- Formal goal replay (actual owner PQE candidate): 8 scoped checks pass; P03 exit, P04-01, P04-02 PARTIAL; P04-03..10 UNVERIFIED. 0/11 formal conditions met. Reserved verified.external.* checks not supplied: these explicitly represent missing independent artifacts, not tests or claimed attestations. All ten official P04 gates OPEN.
- Structural PR inventory: 162 open, 155 draft, 157 direct parent dependencies; five roots based on main. No structural self/duplicate head/cycle or base SHA drift found in this snapshot. No semantic duplication/merge disposition asserted; every row UNREVIEWED. Inventory predates this PR.
## Reproduction
Use exact owner PQE PR #5 SHA and Python/Node dependencies from the repository; no paid service required. From ABC root:
```bash
python - <<'PY'
import json
from pathlib import Path
from pqe.config import parse_config
from pqe.orchestrator import run_pipeline, RunOptions
root=Path.cwd()
contract=json.loads(Path("docs/06-quality/evidence/PQE-ABC-S2-20261217/pqe-gate-contract.json").read_text())
report=run_pipeline(parse_config(contract,root),RunOptions(only=["commands"],out_dir=Path("/tmp/abc-pqe-gates")))
print(report["decision"])
PY
```
The local run reports the parent SHA because edits were not committed yet; manifest identifies exact source/test blobs and actual evidence hashes. Verify exact PR head CI separately before any acceptance.
## Blocking work and next steps
- P03: physical tablet/phone, VoiceOver/NVDA, paired client/specialist, six references or independent visual exception, closed-session retention/revocation privacy decision (UX-03-CONSENT-08), exact head browser CI and independent reviewer.
- P04-01: independent ordered PR disposition/review, immutable contract + migration 0018 on real PG16, rebaseline latest source.
- P04-02 through 10: owner/operator approval #63 and topology/cost, managed PKI, private PG16 client-certificate/PITR, workload identities/RLS/consent, private independently deployed engines/live IDs, real replay/resilience, professional/privacy/security independent review, measured SLO/observability/recovery, independent phase acceptance.
- #80 architecture proposal not ratified; no new production alias/ENG07 route. #82 actual PG16 and multi-process requirement remains. Do not enable held resume merely to show a successful response.
- Full runtime suite: PQE NO_GO, 1243 collected, 841 passed, 391 skipped, 1 failed + 10 errors (all eleven lacked ABC_TEST_PG_ADMIN_DSN). All 1243 per-case receipts and redacted raw output in full-runtime; no tests disabled or changed to hide missing infrastructure. Requires disposable PG16 CI rerun, not production. No later phase or other project marked completed; resume in order after acceptance or explicit authorization for independent non-gated work. 
