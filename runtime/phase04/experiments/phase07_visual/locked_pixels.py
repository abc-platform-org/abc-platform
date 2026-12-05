"""Phase 07 deterministic compositing on generated pixel grids, offline only."""
from __future__ import annotations

from io import BytesIO
import json

from PIL import Image, ImageChops, ImageDraw

from abc_foundation.eng04_visual_qa import inspect_visual_fidelity

SIZE = (48, 48)
PALETTES = {"dim_grid": 45, "middle_grid": 110, "bright_grid": 170}
PROBES = {"locked_adjacent": (40, 10), "protected_patch": (20, 35)}
EDIT = (8, 4, 39, 21)
PROTECTED = (12, 27, 35, 43)


def _png(image):
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def _fixture(palette):
    base = PALETTES[palette]
    source = Image.frombytes("RGB", SIZE, bytes(
        base + (x * 3 + y * 5 + c * 11) % 70
        for y in range(SIZE[1]) for x in range(SIZE[0]) for c in range(3)))
    candidate = ImageChops.invert(source)  # Deliberately touches the full grid.
    editable, protected = Image.new("L", SIZE), Image.new("L", SIZE)
    ImageDraw.Draw(editable).rectangle(EDIT, fill=255)
    ImageDraw.Draw(protected).rectangle(PROTECTED, fill=255)
    return source, candidate, editable, protected


def _validate_inputs(source, candidate, editable, protected):
    if (source.size != SIZE or candidate.size != SIZE
            or source.mode != "RGB" or candidate.mode != "RGB"
            or any(m.size != SIZE or m.mode != "L" for m in (editable, protected))):
        raise ValueError("FIXTURE_GEOMETRY_MISMATCH")
    if any({color for color, count in enumerate(m.histogram()) if count} != {0, 255}
           for m in (editable, protected)):
        raise ValueError("EMPTY_OR_NON_BINARY_MASK")
    if ImageChops.multiply(editable, protected).getbbox() is not None:
        raise ValueError("EDIT_OVERLAPS_PROTECTED")


def _composite(source, candidate, editable, protected):
    _validate_inputs(source, candidate, editable, protected)
    return Image.composite(candidate, source, editable)


def _flip_one(image, point):
    r, g, b = image.getpixel(point)
    image.putpixel(point, (r ^ 1, g, b))


def run_case(palette, probe="clean"):
    """Generate inputs internally and return diagnostics, never media or approval."""
    source, candidate, editable, protected = _fixture(palette)
    original = source.tobytes()
    output = _composite(source, candidate, editable, protected)
    if probe == "no_edit":
        output = source.copy()
    elif probe in PROBES:
        _flip_one(output, PROBES[probe])
    elif probe != "clean":
        raise ValueError("UNKNOWN_FIXTURE_PROBE")

    # Existing decoded-pixel audit consumes PNGs independently of the compositor.
    qa = inspect_visual_fidelity(before_bytes=_png(source), after_bytes=_png(output),
                                 editable_mask_png=_png(editable),
                                 protected_face_mask_png=_png(protected))
    measured = qa["measured"]
    return {
        "palette": palette, "probe": probe, "qa_status": qa["visual_qa_status"],
        "source_sha256": qa["source_pixel_digest"], "output_sha256": qa["candidate_pixel_digest"],
        "source_unchanged": source.tobytes() == original,
        "edited_within_mask": measured["edited_within_mask"],
        "changed_outside_mask": measured["changed_outside_edit_mask"],
        "changed_in_protected_patch": measured["changed_within_protected_face"],
        "failures": qa["failures"], "identity_verified": qa["identity_verified"],
        "release_approved": qa["release_approved"],
        "execution_authorized": qa["execution_authorized"],
    }


def report():
    return {"schema": "abc.phase07.locked-pixels.v1.review", "scope": "SYNTHETIC_OFFLINE_ONLY",
            "cases": [run_case(palette, probe) for palette in PALETTES
                      for probe in ("clean", *PROBES, "no_edit")]}


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
