# WP01 v4 corrective admission (2026-12-19)

Scope: engineering reconciliation only; independent acceptance and release remain pending.
Recovery: `455f50354f2b433fa8c533f67a30a20d3c7c1025` (previous exact candidate).
PR #229; author Salehe; designated independent reviewer hypermindedd (GitHub ID 311761464).
No production deployment, main merge, WP02, or historical SQL activation.

- Previous private receipt-only acceptance is retired; use `scripts/wp01_review_gate.py independent --private-ledger /secure/path/to/ledger.json` with a GitHub token able to read collaborator permissions.
- Phase04 historical validator runs at its original audit commit 982b417; all 17 historical locks preserved.
- Current Phase04 validator checks full Git blob/mode delta from the historical baseline to the reconciled source and denies further unreviewed source drift.
- Private review ledger (do not publish; public index contains only PR numbers, counts and the digest): 168 historical PR heads, 20 divergent PRs, 108 original file dispositions; one distinct SQL migration from #75 remains historical-only.
- Run `python scripts/wp01_review_gate.py provenance --private-ledger /secure/path/to/ledger.json` in the controlled audit workspace. The original refs must remain reachable, and every row is pending independent semantic acceptance.
- An independent human must inspect the ledger, original PRs, candidate diff, exact-head results, and the specific #75 hold. Generate the required review body with `python scripts/wp01_review_gate.py review-template`, then submit it as a GitHub APPROVE review on the actual candidate commit. An author, agent acting as author, comment, label, stale review, missing permission, or offline receipt is insufficient.
- PQE reconciliation runs new public index and source provenance checks and adversarial admission probes along with all recovered functionality. These synthetic probes are not the human review.
- WP01 closure requires all four original exit gates, live independent admission, hosted exact-tree evidence, and current rollback rehearsal. Do not infer closure from this document.
