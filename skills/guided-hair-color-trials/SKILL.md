---
name: guided-hair-color-trials
description: Replay bounded synthetic operator-guided hair color trials with independent region QA and an explicit adversarial hold.
---

# Guided hair color trials
- **ID:** ABC-L07-02-GUIDED-COLOR-01 / 1.0.
- **Owner:** ABC Engineering; independent specialist approval is not part of this fixture proof.
- **Source:** [candidate and limitations](../../docs/05-delivery/ABC_PHASE07_GUIDED_HAIR_COLOR_FA.md).
- **Inputs:** pinned Pillow, exact candidate checkout and built-in procedural fixtures only. No file input, photos, URLs, identifiers, real clients or production deployment.
- **Output:** development-only digest, independent region counters, explicit abstentions and an open segmentation failure. A reviewed-preview flag never authorizes use or demonstrates real identity preservation.
- **Stop:** do not advance real media or Phase 08 on this report. Do not remove or relabel the attached distractor when changing the classifier. Keep an independent contour oracle and re-evaluate it explicitly. Drop this experiment-only branch to roll back; there is no runtime state.
- **Use:** from runtime/phase04:

```sh
python -m experiments.phase07_visual.guided_hair_trials --check
python -m unittest discover -s tests -p test_guided_hair_color.py -v
```
