---
name: live-synthetic-visual-device
description: Build and replay the Phase 07 browser-local guided hair color probe and its Python parity controls.
---

# Live synthetic visual device trial

- **ID:** ABC-L07-LIVE-DEVICE-0.1.0. **Owner:** ABC Engineering; device operator and independent reviewer are separate.
- **Scope:** [live device evidence](../../docs/05-delivery/ABC_PHASE07_LIVE_DEVICE_ENGINE_FA.md). Only built-in nonhuman samples, reference SHA-256 values, vetted independent contours and fixed palettes. Never enable uploads, camera, private data, connected apps or image inputs on this route.
- **Behavior:** Local color-region calculation, contour agreement, bounded composite and independent byte audit. Mismatches or missing input show no preview. No computed previews embedded in the page, no actual human identity assertion, no release grant.
- **Witnesses:** Node parity over complete development corpus, browser trial with a good case and a negative case, and separately the actual target device receipt (exact version and tested browser). Do not count previous precomputed tile tests as live-device evidence.
- **Rollback:** drop the experiment branch to return to #184. When using the authorized ephemeral private preview, remove the new path or restore the previous deployment; do not extend the original expiry or add viewers.

From runtime/phase04, using the pinned dependencies:

```sh
python -m experiments.phase07_visual.live_device.build --corpus /tmp/abc-live-parity.json
node experiments/phase07_visual/live_device/verify_parity.mjs /tmp/abc-live-parity.json
python -m experiments.phase07_visual.live_device.build /tmp/abc-live-probe.html
```

Using a trusted HTTPS or loopback test context, run the full suite, inspect the receipt, and verify a rejected case never shows an old result. The browser measures only local synthetic execution time. Do not use this scope to change a production contract or a phase decision.
