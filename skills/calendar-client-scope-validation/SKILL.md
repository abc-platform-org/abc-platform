---
name: calendar-client-scope-validation
description: Verify ABC customer lookup, booking linkage, same-branch history and purpose-bound consent checks with synthetic appointments. Not for enrolling real customers or issuing consent.
metadata:
  version: "1.0"
  abc-id: ABC-SK-CALENDAR-CLIENT-01
---

Use only a disposable PostgreSQL database and signed synthetic identities. Run [client and consent tests](../../runtime/phase04/tests/test_calendar_clients.py) and the [booking picker journey](../../runtime/phase04/tests/test_calendar_booking_choices.py).

- Seed names that match in two branches and in two organizations sharing the same branch reference. Search by literal name. Compare allowed and revoked identities and ensure only name and opaque ID are returned.
- Choose an existing customer and book through the official command. Verify the committed appointment shows in both the same-day calendar and the same-customer history. Do not accept a fixture or local-storage row as evidence.
- Check CAPTURE-only, wrong session, missing AI consent, expired and withdrawn evidence. Never turn a verified evidence response into a token or assume marketing opt-in. Stop if any real execution or privacy boundary is touched.
- Record source commit, test counts and recovery checkpoint. Disable the local workspace or revert the candidate without deleting records. See [handoff](../../docs/05-delivery/ABC_PHASE10_CLIENT_WORKSPACE_FA.md).
