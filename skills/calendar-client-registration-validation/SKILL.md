---
name: calendar-client-registration-validation
description: Verify ABC client registration, safe retries and booking into the same new customer record on a disposable database. Not for enrolling real people or collecting consent.
metadata:
  version: "1.0"
  abc-id: ABC-SK-CLIENT-REGISTER-01
---

Exercise [the create-client contract](../../contracts/v1/openapi.json) and [registration tests](../../runtime/phase04/tests/test_client_registration.py) with a signed synthetic identity and disposable PostgreSQL.

- Verify active reception or manager membership, branch ambiguity denial, canonical response shape, and no contact/consent fields. Use distinct request keys to prove namesakes stay distinct; never use a name as identity.
- Drop the response after commit and retry with the identical command and key. Verify exactly one admission, one profile and one registration receipt, then book without typing a customer identifier and confirm the appointment in the new profile's history.
- Inject a receipt insert failure in the disposable database. Assert that neither admission nor profile survived. Do not retry an uncertain mutation with a new key to make a test pass.
- Stop at verified local evidence. Record the exact revision and baseline; [roll back by disabling the workspace](../../docs/05-delivery/ABC_PHASE10_CLIENT_REGISTRATION_FA.md), not by deleting records.
