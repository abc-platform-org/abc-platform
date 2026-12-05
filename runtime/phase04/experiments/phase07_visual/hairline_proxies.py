"""Synthetic irregular hairline proxies: test edge math, not hair realism."""
from __future__ import annotations

from itertools import product
import json

from PIL import Image, ImageDraw

from abc_foundation.eng04_visual_qa import inspect_visual_fidelity

from . import locked_pixels as hard, soft_edge as soft

POLYGONS = {
    "stepped": ((7, 9), (16, 4), (29, 5), (40, 10), (42, 20), (34, 22),
                (28, 19), (23, 23), (15, 20), (7, 22)),
    "parted": ((5, 8), (17, 4), (30, 6), (41, 9), (43, 22), (31, 24),
               (28, 17), (24, 15), (19, 24), (7, 20)),
    "swept": ((4, 19), (11, 9), (25, 5), (36, 4), (44, 9), (45, 20),
              (36, 23), (28, 19), (19, 22), (12, 23)),
}
LIGHT = {"low": 48, "mid": 92, "high": 136}
WIDTHS = (1, 3)


def fixture(shape, light):
    base = LIGHT[light]
    w, h = hard.SIZE
    # Colored stripe patterns stand in for strand and background texture.
    source = Image.frombytes("RGB", hard.SIZE, bytes(
        base + ((3 * x + 2 * y + 7 * c) % 41) + ((x + y // 3) % 4) * 7
        for y in range(h) for x in range(w) for c in range(3)))
    proposed = source.point(lambda x: min(255, x + 34))
    mask, protected = Image.new("L", hard.SIZE), Image.new("L", hard.SIZE)
    draw = ImageDraw.Draw(mask)
    draw.polygon(POLYGONS[shape], fill=255)
    if shape == "parted":
        draw.polygon(((13, 11), (18, 10), (16, 15), (13, 14)), fill=0)
    ImageDraw.Draw(protected).ellipse((11, 28, 37, 44), fill=255)
    return source, proposed, mask, protected


def boundary_jump(source, result, mask):
    """Sum RGB L1 of added contrast on pixel pairs crossing the binary mask."""
    terms = []
    w, h = mask.size
    for y in range(h):
        for x in range(w):
            a = (x, y)
            for b in ((x + 1, y), (x, y + 1)):
                if b[0] >= w or b[1] >= h or mask.getpixel(a) == mask.getpixel(b):
                    continue
                src_a, src_b = source.getpixel(a), source.getpixel(b)
                dst_a, dst_b = result.getpixel(a), result.getpixel(b)
                terms.append(sum(abs((c - d) - (e - f)) for c, d, e, f
                                 in zip(dst_a, dst_b, src_a, src_b)))
    if not terms:
        raise ValueError("NO_TEST_BOUNDARY")
    return len(terms), sum(terms)


def run_case(shape, light, width, *, injected=False):
    source, proposed, mask, protected = fixture(shape, light)
    hard_result = hard._composite(source, proposed, mask, protected)
    soft_result, _ = soft._composite(source, proposed, mask, protected, width)
    edges, hard_jump = boundary_jump(source, hard_result, mask)
    _, soft_jump = boundary_jump(source, soft_result, mask)
    if injected:  # A single-channel perturbation in the protected ellipse.
        hard._flip_one(soft_result, (24, 36))
    qa = inspect_visual_fidelity(before_bytes=hard._png(source), after_bytes=hard._png(soft_result),
                                 editable_mask_png=hard._png(mask),
                                 protected_face_mask_png=hard._png(protected))
    return {
        "shape": shape, "light": light, "width": width, "injected": injected,
        "boundary_pairs": edges, "hard_jump_sum": hard_jump, "soft_jump_sum": soft_jump,
        "edge_metric_before_injection": True,
        "qa_status": qa["visual_qa_status"], "failures": qa["failures"],
        "outside_changes": qa["measured"]["changed_outside_edit_mask"],
        "protected_changes": qa["measured"]["changed_within_protected_face"],
        "source_pixel_sha256": qa["source_pixel_digest"],
        "output_pixel_sha256": qa["candidate_pixel_digest"],
        "identity_verified": qa["identity_verified"], "release_approved": qa["release_approved"],
    }


def report():
    cases = [run_case(shape, light, width, injected=mutated)
             for shape, light, width, mutated in product(POLYGONS, LIGHT, WIDTHS, (False, True))]
    return {"schema": "abc.phase07.synthetic-hairline-proxies.v1.review",
            "scope": "SYNTHETIC_OFFLINE_ONLY", "cases": cases}


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
