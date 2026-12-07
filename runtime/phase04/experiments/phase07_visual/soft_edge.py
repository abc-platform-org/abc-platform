"""Inward-only feathering on generated pixel grids. Never publishes media."""
from __future__ import annotations

from hashlib import sha256
import json

from PIL import Image

from abc_foundation.eng04_visual_qa import inspect_visual_fidelity
from abc_foundation.inward_feather import inward_alpha as _alpha

from . import locked_pixels as hard

WIDTHS = (1, 3, 6)
def _composite(source, candidate, editable, protected, width):
    hard._validate_inputs(source, candidate, editable, protected)
    alpha = _alpha(editable, width)
    return Image.composite(candidate, source, alpha), alpha


def run_case(palette, width, probe="clean"):
    """Return checksums and diagnostics for internally generated fixtures only."""
    source, candidate, editable, protected = hard._fixture(palette)
    source_bytes = source.tobytes()
    output, alpha = _composite(source, candidate, editable, protected, width)
    if probe in hard.PROBES:
        hard._flip_one(output, hard.PROBES[probe])
    elif probe != "clean":
        raise ValueError("UNKNOWN_FIXTURE_PROBE")
    qa = inspect_visual_fidelity(before_bytes=hard._png(source), after_bytes=hard._png(output),
                                 editable_mask_png=hard._png(editable),
                                 protected_face_mask_png=hard._png(protected))
    hist = alpha.histogram()
    measured = qa["measured"]
    return {
        "palette": palette, "width_px": width, "probe": probe,
        "edge_pixels": sum(hist[1:255]), "core_pixels": hist[255],
        "levels": [i for i, count in enumerate(hist) if count],
        "alpha_sha256": sha256(alpha.tobytes()).hexdigest(),
        "source_sha256": qa["source_pixel_digest"], "output_sha256": qa["candidate_pixel_digest"],
        "source_unchanged": source.tobytes() == source_bytes,
        "changed_outside_mask": measured["changed_outside_edit_mask"],
        "changed_in_protected_patch": measured["changed_within_protected_face"],
        "qa_status": qa["visual_qa_status"], "failures": qa["failures"],
        "identity_verified": qa["identity_verified"], "release_approved": qa["release_approved"],
        "execution_authorized": qa["execution_authorized"],
    }


def report():
    return {"schema": "abc.phase07.soft-edge.v1.review", "scope": "SYNTHETIC_OFFLINE_ONLY",
            "cases": [run_case(palette, width, probe) for palette in hard.PALETTES
                      for width in WIDTHS for probe in ("clean", *hard.PROBES)]}


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
