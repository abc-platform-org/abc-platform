---
name: calendar-guided-booking-validation
description: Verify an ABC booking picker against the authorized live agenda and final transactional booking, especially when a shown slot becomes unavailable. Use for calendar picker changes, not real bookings or release approval.
metadata:
  version: "1.0"
  abc-id: ABC-SK-CALENDAR-BOOK-01
---

# Verify a guided appointment booking

Run against a disposable PostgreSQL database with synthetic appointments and a signed test identity. The ABC maintainer owns the result; independent production approval is out of scope. See the [handoff and rollback](../../docs/05-delivery/ABC_PHASE10_BOOKING_CHOICES_FA.md), [choice contract](../../contracts/review/abc_calendar_booking_choices.v1.openapi.json), and [executable examples](../../runtime/phase04/tests/test_calendar_booking_choices.py).

1. Load branches, active services and slots through the same entry point the user sees. Verify missing, revoked and ambiguous branch access. Use staff in two branches and a branch at capacity. Never use availability as authorization to book.
2. For a selected slot, commit a competing synthetic appointment after the browser receives the choices. Submit the original selection. Verify the database returns a conflict, no second receipt is written, and the browser drops the old slot and shows refreshed choices.
3. Select a different slot, book successfully, and verify that the same day agenda contains the confirmed record without typing an appointment identifier. Repeat with a response lost after the database commit: retry with the same idempotency key; do not assemble a second booking.
4. Record exact commit, database/browser version, fixture scope, commands, outcome and rollback. Stop on cross-scope data, a duplicate receipt, an unverified identity, or a real external destination. Disable the local workspace to revert the UI without deleting bookings.
