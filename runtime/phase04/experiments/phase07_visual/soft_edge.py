"""Inward-only feathering on generated pixel grids. Never publishes media."""
from __future__ import annotations

from hashlib import sha256
import json

from PIL import Image, ImageChops, ImageFilter, ImageOps

from abc_foundation.eng04_visual_qa import inspect_visual_fidelity

from . import locked_pixels as hard

WIDTHS = (1, 3, 6)
MAX_WIDTH = 8


def _alpha(editable, width):
    """Assign partial opacity only inside the mask; treat outside frame as zero."""
    if type(width) is not int or not 1 <= width <= MAX_WIDTH:
        raise ValueError("UNSUPPORTED_SOFT_EDGE_WIDTH")
    pad = width + 1
    frame = ImageOps.expand(editable, border=pad, fill=0)
    box = (pad, pad, pad + editable.width, pad + editable.height)
    alpha = Image.new("L", editable.size)
    for depth in range(1, width + 1):
        inner = frame.filter(ImageFilter.MinFilter(3))
        ring = ImageChops.subtract(frame, inner).crop(box)
        alpha.paste(255 * depth // (width + 1), mask=ring)
        frame = inner
    core = frame.crop(box)
    if core.getbbox() is None:
        raise ValueError("SOFT_EDGE_CORE_EMPTY")
    alpha.paste(255, mask=core)
    return alpha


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
