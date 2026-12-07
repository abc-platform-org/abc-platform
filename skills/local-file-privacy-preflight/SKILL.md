---
name: local-file-privacy-preflight
description: Reproduce a loopback-only synthetic file selection and fail-closed intake check for ABC.
---

# Local file privacy preflight
- **ID:** ABC-L07-LOCAL-FILE-ENG-0.1.0; development-only. **Owner:** ABC Engineering.
- **Scope:** [evidence and release limits](../../docs/05-delivery/ABC_PHASE07_DEVICE_LOCAL_INPUT_FA.md). Generated fixtures only; no real photo, upload, cloud deployment, permissions change or formal acceptance.
- **Inputs and stop:** exact synthetic fixture SHA, reviewed local origin, visible offline page, valid bounded input headers and no lock failure. Reconnecting or leaving the page clears the temporary preview. Stop if any precondition fails; never loosen the allowlist to work around a failed test.
- **Output:** transient preview and bounded status. No file export, reported personal data or persistent workspace state in the browser. No guarantee of OS/gallery/cloud deletion.
- **Rollback:** drop this lab-only branch; runtime and temporary synthetic preview site remain unchanged.

From runtime/phase04:

```sh
node --test experiments/phase07_visual/local_input/intake.test.mjs
python -m experiments.phase07_visual.local_input.build /tmp/abc-managed-synthetic
python -m experiments.phase07_visual.local_input.verify_browser /tmp/abc-managed-synthetic --engine webkit --binary /path/to/wpe/MiniBrowser
```

Browser verification requires a suitable installed Playwright runner and binds to loopback only. An actual approved device and consent-linked binary require separate release work.
