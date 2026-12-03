# ENG-05 source evidence: two official copies, no professional promotion

**Result:** at the UTC time in the [new machine-readable receipt](../../governance/abc_eng05_trgs530_two_official_sources_2026-12-03.v1.review.json),
two separately retrieved official endpoints yielded byte-identical copies of
TRGS 530, edition 20 April 2023. Strict PDF parsing confirmed 15 pages and the
document's identifying metadata. The 741,429 bytes from each endpoint hash to
`356fc7d7ef4d4dc56ae687c72dfbf00d156b65ae494553f15f0060d7b46b5628`,
also matching the archived BGW receipt. No raw PDF, extracted text or claims
were added to the repository.

- [BAuA published TRGS listing](https://www.baua.de/DE/Angebote/Regelwerk/TRGS/TRGS)
  lists this edition; the [BAuA PDF](https://www.baua.de/DE/Angebote/Regelwerk/TRGS/pdf/TRGS-530.pdf?__blob=publicationFile)
  and [BGW publication entry](https://www.bgw-online.de/bgw-online-de/service/medien-arbeitshilfen/medien-center/technische-regeln-fuer-gefahrstoffe-friseurhandwerk-20628)
  identify the two official distribution paths.
- This proves an observed byte match, **not** a publisher-signed checksum,
  applicable legal advice, permission for commercial ingestion, competence of
  a reviewer, or current knowledge for a customer decision. The scope is
  occupational safety for salon staff in Germany, not a customer treatment SOP.
- The dated historical intake and earlier CI receipt remain immutable. The
  compare mode distinguishes byte match, different bytes under the same
  edition label, and fewer than two verified sources. Neither a byte match
  nor format validation authorizes ingestion or dispatch.

## Exact next reviewer handoff (not sent or assumed)

Bind any independent evidence to **case `eng05-de-hair-color-worker-safety-trgs530-20230420`**,
the SHA-256 above, edition, jurisdiction, service and intended use.

| Evidence | Reviewer / decision needed |
|---|---|
| Permitted use and rights | Independent rights reviewer records scope-specific ingestion, commercial use and distribution basis separately. |
| Qualification and statement review | Independently verify the specialist and signing authority. Review exact source/claim boundaries, including a distinct second reviewer for safety-critical claims where required. |
| Fit for ENG‑06 | Identify usable professional knowledge relevant to the intended customer decision or document the source as not applicable. Do not treat occupational safety alone as decision authority. |
| Operational acceptance | Apply the unresolved architecture and independent acceptance gates in [#79](https://github.com/abc-platform-org/abc-platform/issues/79), [#80](https://github.com/abc-platform-org/abc-platform/issues/80), and [#82](https://github.com/abc-platform-org/abc-platform/issues/82). |

Until then, ENG-05 ingestion and ENG-06 dispatch stay disabled. The correlated
review path from [#113](https://github.com/abc-platform-org/abc-platform/pull/113)
continues to record only the blocked outcome.

## Reproduce

With Python and the pinned PDF-checking dependency from Foundation CI
(`pypdf==5.9.0`), use:

```sh
python scripts/eng05_trgs530_pdf_byte_probe.py --compare-current --output compared.json
```

The probe performs bounded HTTPS reads only. Exact publisher endpoints are
pinned and cross-publisher redirects are rejected. Treat an incomplete
observation as such and never overwrite the dated baseline.
