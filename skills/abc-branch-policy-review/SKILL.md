---
name: abc-branch-policy-review
description: Verify a synthetic branch-policy change stays scoped, versioned, auditable and enforced across operational reads and writes.
---

# Branch policy rehearsal

Passport: `ABC-SK-L10-BRANCH-POLICY-01`, v1.0, local rehearsal only. Owner: ABC Salon OS engineering. Independent reviewer unassigned. Phase 10/AB-03. Reference and recovery: [Phase 10 exit assessment](../../docs/05-delivery/ABC_PHASE10_EXIT_REVIEW_FA.md).

- In a disposable store, seed two branches under one tenant and one unrelated tenant. Use separate fixture administrator, desk, cashier, manager, specialist and observer IDs. Never use production credentials or customer data.
- Assert a versioned rule is appended once; retry the exact command, reject changed input and race two writes at the same prior version.
- Suspend and reinstate an existing scoped role. Assert scope cannot be widened. Check that a write permission captured before suspension cannot book, invoice, approve or execute afterward. A read-only user must not mutate.
- Move a shift and disable a service. Reject new unsupported bookings and checkouts, retain the previous receipts, and confirm the other branch is unaffected. Search only role-allowed projections and suppress records with revoked consent.
- Fail closed on modified policy evidence. Record the pinned source and exact test result; do not count a fixture as managed identity proof, independent acceptance, or release authority. Stop before any external delivery, provider or production action.

Example and automated verification: `runtime/phase04/tests/test_phase10_branch_policy.py` and `runtime/phase04/experiments/phase10_salon/rehearse_phase10.py`. For reuse, pin this version and revalidate authorization, scopes and privacy in the destination.
