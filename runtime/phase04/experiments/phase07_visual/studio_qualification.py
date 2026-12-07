"""Reproducible Stage 07 engineering evidence; no input media or release authority."""
import argparse
import hashlib
import json
from itertools import product
from pathlib import Path

from PIL import Image

from abc_foundation.eng04_visual_qa import inspect_visual_fidelity
from abc_foundation.synthetic_capture_quality import _measure
from abc_foundation.synthetic_preview_visual import (
    PALETTES,
    PROFILE,
    SIZE,
    calibration_masks,
    png_bytes,
    render_calibration,
)

REPORT_PATH = Path(__file__).with_name("studio_qualification.synthetic.v1.json")
# These are ordinary color tiles, not people or proxies for demographic claims.
ILLUMINATION = (("DIM_GRADIENT", -34, 20), ("EVEN", 0, 0), ("BRIGHT_GRADIENT", 44, -25))
POSITION = (("SHIFT_LEFT", -17), ("CENTER", 0), ("SHIFT_RIGHT", 17))
SWATCH = (("AMBER", (142, 92, 43)), ("VIOLET", (81, 72, 130)), ("TEAL", (36, 112, 104)))
TEXTURE = (("COARSE", 12), ("FINE", 4), ("DIAGONAL", 7))

INTAKE_EXPECTED = {
    "REFERENCE": (),
    "REFERENCE_ALT": (),
    "LOW_LIGHT": ("UNDEREXPOSED",),
    "SOFT_FOCUS": ("INSUFFICIENT_DETAIL",),
    "TOO_SMALL": ("INSUFFICIENT_RESOLUTION",),
    "OVEREXPOSED": ("OVEREXPOSED",),
}

REVIEW_REQUIRED = "REQUIRES_REVIEW"
LOCKED_FAILURE = "LOCKED_REGION_PIXELS_CHANGED"
PROTECTED_FAILURE = "PROTECTED_FACE_PIXELS_CHANGED"


def calibration_tile(light, position, swatch, texture):
    """Build an entirely procedural stress tile; the fixture mask does not move."""
    _, base, gradient = light
    _, offset = position
    _, rgb = swatch
    texture_name, cell = texture
    width, height = SIZE
    samples = []
    for y in range(height):
        for x in range(width):
            displaced_x = x + offset
            stripe = displaced_x + y if texture_name == "DIAGONAL" else displaced_x
            texture_signal = 24 if (stripe // cell + y // cell) % 2 else -24
            # Make the position axis observable even when its shift equals one
            # texture period. This is not a pose or segmentation test.
            tile_signal = 18 if 65 <= displaced_x < 158 and 48 <= y < 136 else 0
            brightness = base + (gradient * x // (width - 1)) + texture_signal + tile_signal
            samples.extend(max(0, min(255, channel + brightness)) for channel in rgb)
    return Image.frombytes("RGB", SIZE, bytes(samples))


def _count_changes(source, output, editable, protected):
    """Cross-check decoded QA via direct channel comparison, not its helpers."""
    inside = outside = in_protected = 0
    original = source.tobytes()
    edited = output.tobytes()
    for index, (allowed, locked) in enumerate(zip(editable.tobytes(), protected.tobytes(), strict=True)):
        start = index * 3
        if original[start:start + 3] != edited[start:start + 3]:
            inside += bool(allowed)
            outside += not allowed
            in_protected += bool(locked)
    return inside, outside, in_protected


def _observe(source, output, editable, protected):
    qa = inspect_visual_fidelity(
        before_bytes=png_bytes(source),
        after_bytes=png_bytes(output),
        editable_mask_png=png_bytes(editable),
        protected_face_mask_png=png_bytes(protected),
    )
    measured = qa["measured"]
    counts = _count_changes(source, output, editable, protected)
    if counts != (
        measured["edited_within_mask"],
        measured["changed_outside_edit_mask"],
        measured["changed_within_protected_face"],
    ):
        raise RuntimeError("direct pixel count disagrees with decoded visual QA")
    # Even a clean calibration tile can never make a claim about a human.
    if any(qa[key] is not False for key in (
        "release_approved", "execution_authorized", "identity_verified",
        "face_region_annotation_verified", "reference_provenance_verified",
    )):
        raise RuntimeError("visual QA exceeded synthetic review authority")
    return {
        "source_digest": qa["source_pixel_digest"],
        "output_digest": qa["candidate_pixel_digest"],
        "inside": counts[0],
        "outside": counts[1],
        "protected": counts[2],
        "status": qa["visual_qa_status"],
        "failures": qa["failures"],
    }


def _negative_controls():
    pixels = calibration_tile(ILLUMINATION[1], POSITION[1], SWATCH[0], TEXTURE[0])
    editable, protected = calibration_masks()
    rendered = Image.frombytes("RGB", SIZE, render_calibration(pixels.tobytes()).pixels)
    # Alter one channel in a single pixel to verify the zero-tolerance rule.
    cases = (
        ("NO_EDIT", None, ("NO_EDIT_WITHIN_ALLOWED_REGION",), (0, 0)),
        ("OUTSIDE", (0, 0), (LOCKED_FAILURE,), (1, 0)),
        ("PROTECTED", (100, 170), (LOCKED_FAILURE, PROTECTED_FAILURE), (1, 1)),
    )
    reports = {}
    for name, point, failures, unwanted in cases:
        output = pixels.copy() if point is None else rendered.copy()
        if point is not None:
            red, green, blue = pixels.getpixel(point)
            output.putpixel(point, ((red + 1) % 256, green, blue))
        observed = _observe(pixels, output, editable, protected)
        if (observed["status"] != "FAILED" or observed["failures"] != list(failures)
                or (observed["outside"], observed["protected"]) != unwanted):
            raise RuntimeError(f"negative control did not fail as expected: {name}")
        reports[name] = observed
    return reports


def build_report():
    editable, protected = calibration_masks()
    observations = []
    source_digests = set()
    for axes in product(ILLUMINATION, POSITION, SWATCH, TEXTURE):
        dimensions = [axis[0] for axis in axes]
        source = calibration_tile(*axes)
        outputs = []
        for variant in PALETTES:
            render = render_calibration(source.tobytes(), variant)
            result = Image.frombytes("RGB", SIZE, render.pixels)
            observed = _observe(source, result, editable, protected)
            if (observed["status"] != REVIEW_REQUIRED or observed["failures"]
                    or observed["inside"] < 1 or observed["outside"] or observed["protected"]
                    or (observed["source_digest"], observed["output_digest"], observed["inside"])
                    != (render.source_digest, render.preview_digest, render.changed_inside)):
                raise RuntimeError(f"unexpected local visual result: {dimensions}, {variant}")
            observations.append({"axes": dimensions, "variant": variant, **observed})
            outputs.append(observed["output_digest"])
        if len(set(outputs)) != len(PALETTES) or observed["source_digest"] in source_digests:
            raise RuntimeError(f"ambiguous calibration coverage: {dimensions}")
        source_digests.add(observed["source_digest"])

    intake = {}
    for fixture, expected in INTAKE_EXPECTED.items():
        report = _measure(fixture)
        status = "RETAKE_REQUIRED" if expected else "READY_FOR_SYNTHETIC_REVIEW"
        if (report["issues"] != list(expected) or report["status"] != status
                or report["stored"] is not False or report["customer_media_accepted"] is not False
                or report["execution_authorized"] is not False):
            raise RuntimeError(f"unexpected intake control: {fixture}")
        intake[fixture] = {key: report[key] for key in ("status", "issues", "source_pixel_digest")}

    return {
        "report_id": "ABC-L07-03-LOCAL-01",
        "schema_version": 1,
        "scope": "PROCEDURAL_RGB_TILES_ONLY",
        "profile": PROFILE,
        "template_count": len(source_digests),
        "observation_count": len(observations),
        "axis_order": ["illumination", "position", "color_swatch", "pattern"],
        "observations": observations,
        "intake_controls": intake,
        "negative_controls": _negative_controls(),
        "phase_07_accepted": False,
        "phase_08_entry_authorized": False,
    }


def summarize(report):
    """Pin all observations without storing pixels or duplicating a long row list."""
    summary = {key: value for key, value in report.items() if key != "observations"}
    observations = report["observations"]
    encoded = json.dumps(observations, sort_keys=True, separators=(",", ":")).encode("utf-8")
    summary["observations_sha256"] = hashlib.sha256(encoded).hexdigest()
    summary["by_variant"] = {}
    for variant in PALETTES:
        group = [case for case in observations if case["variant"] == variant]
        summary["by_variant"][variant] = {
            "count": len(group),
            "inside_min": min(case["inside"] for case in group),
            "inside_max": max(case["inside"] for case in group),
            "outside_max": max(case["outside"] for case in group),
            "protected_max": max(case["protected"] for case in group),
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare with the pinned synthetic evidence")
    mode.add_argument("--details", action="store_true", help="show all observations (no pixel bytes)")
    args = parser.parse_args()
    evidence = build_report()
    report = json.dumps(evidence if args.details else summarize(evidence), indent=2, sort_keys=True) + "\n"
    if args.check:
        if REPORT_PATH.read_bytes() != report.encode("utf-8"):
            parser.exit(1, "Synthetic visual qualification differs from the pinned report.\n")
        print("Verified pinned synthetic visual qualification (review only).")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
