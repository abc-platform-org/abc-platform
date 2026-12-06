---
name: abc-fixture-commerce-replay
description: Verify that an isolated synthetic sales-and-stock rehearsal can be reconstructed from branch-scoped receipts with no external settlement.
---

# ABC fixture commerce replay

Passport: `ABC-SK-L10-COMMERCE-01`, v1.0, verified locally only, package AB-03. Owner: ABC Salon OS engineering. Independent reviewer: unassigned. Source and acceptance: [delivery record](../../docs/05-delivery/ABC_PHASE10_FIXTURE_COMMERCE_FA.md). Review on changes to the quote, receipt, role, currency or event schema. Recovery: discard the disposable database and return to the pinned baseline in the delivery record.

1. Use a fresh, disposable database, synthetic stock, two independent branches and a second tenant. Do not load a credential, personal data or provider adapter.
2. Verify the quote makes no ledger change. Book one service and one good in a single synthetic sale. Recompute gross and movement from the receipt and the pinned catalog. Service quantity does not affect stock.
3. Retry the same checkout concurrently, after recreation of the adapter and after reversal. Match the original receipt, not an assertion that the sale is still active. Try another command with the same checkout and try simultaneous carts competing for the final units.
4. Check read/write branch scope, manager-only reversal and missing receipt. Verify the linked reversal restores stock once. Inject insert failure and terminate a writer before commit in the disposable database. No partially applied balance may survive.
5. Regenerate the evidence twice; compare byte-for-byte and record commit SHA, command, checksum and selected regression count. Keep payment, formal reconciliation and launch/independent approval marked unverified. A hash chain here is an internal consistency check, not a signature or an externally pinned tamper-proof ledger.

Example and automated entry points: `runtime/phase04/experiments/phase10_salon/rehearse_commerce.py` and `runtime/phase04/tests/test_phase10_fixture_commerce.py`. Stop if the workflow expects real money, data, credentials, a production service, or an approval the test cannot supply. For reuse in another project, pin this version and verify its rights, risk, runtime and acceptance separately.
