"""Fixture-only corpus and reproducible trace for the guided local candidate."""
import argparse
import hashlib
from itertools import product
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from .guided_hair_color import Guidance, PALETTES, PROFILE, _anchored_region, _validated_lock, trial

REPORT = Path(__file__).with_name("guided_hair_trials.synthetic.v2.json")
SHAPES = {
    "CROP": ((22,48),(24,34),(37,23),(70,23),(89,31),(98,48),(84,59),(26,59)),
    "FRINGE": ((22,48),(24,31),(41,19),(70,22),(92,34),(98,51),(82,68),(58,57),(27,62)),
    "WAVES": ((22,49),(23,36),(33,31),(42,22),(53,25),(66,19),(76,24),(90,27),(98,48),
              (94,59),(80,64),(65,57),(54,62),(33,56),(28,63)),
}
TINTS = {
    "DARK": (43,31,26), "COPPERED": (102,49,28), "LIGHT": (158,122,64), "SILVER": (134,145,153)
}
LIGHTS = {"SHADE": (-9,2), "MIXED": (10,10)}
BACKGROUNDS = {"TEAL": (41,154,138), "LILAC": (122,98,186)}


def fixture(shape, tint, light, background):
    """Paint a nonhuman calibration illustration, with concealed reference masks.

    Guide tips cover several pixels but never encode contour vertices. The
    exact shape is used only by the independent measurements.
    """
    shift = {"CROP": -5, "FRINGE": 1, "WAVES": 5}[shape]
    points = [(x+shift,y) for x,y in SHAPES[shape]]
    raw = Image.new("L",(128,128))
    ImageDraw.Draw(raw).polygon(points,fill=255)
    face_box = (47+shift,52,75+shift,91)
    accessory = (84+shift,48,89+shift,53)
    lock = Image.new("L",(128,128))
    shapes = ImageDraw.Draw(lock)
    for x1,y1,x2,y2 in (face_box,accessory):
        shapes.rectangle((x1,y1,x2-1,y2-1),fill=255)

    hair, bg = TINTS[tint], BACKGROUNDS[background]
    offset, slope = LIGHTS[light]
    image = Image.new("RGB",raw.size)
    raw_pixels,locked = raw.load(),lock.load()
    out = image.load()
    for y in range(128):
        for x in range(128):
            color = bg
            if raw_pixels[x,y]:
                color = hair
            elif 109 <= x <= 113 and 36 <= y <= 52:
                color = hair  # Same-color isolated object; must not become editable.
            if locked[x,y]:
                color = ((208,158,126) if x<80+shift else (195,203,210))
            texture = ((x*3+y*5)%9)-4
            delta = offset + slope*(x-64)//64 + texture
            out[x,y] = tuple(max(0,min(255,channel+delta)) for channel in color)

    reference = ImageChops.subtract(raw,lock)
    # Coarse annotation is fixed independently of the fine ground-truth polygon.
    # It uses the same few landmark offsets for all templates, with spare area.
    contour = tuple((x+shift,y) for x,y in (
        (17,29),(30,15),(84,15),(104,31),(104,66),(89,77),(20,77),(17,69),
    ))
    guidance = Guidance((10,10,117,104),(face_box,accessory),
        ((43+shift,39),(69+shift,39)),((15,15),(108,79),(57+shift,64)),contour)
    return image,guidance,reference,lock


def blocked_cases():
    image,guidance,_,_ = fixture("CROP","DARK","SHADE","TEAL")
    uniform = Image.new("RGB",image.size,(45,35,30))
    touching = image.copy()
    draw = ImageDraw.Draw(touching)
    seed_color = image.getpixel(guidance.hair_points[1])
    draw.line((guidance.hair_points[1],(116,39)), fill=seed_color,width=5)
    first,second = guidance.hair_points
    conflicts = Guidance(guidance.search,guidance.locks,((50,70),second),guidance.other_points)
    from dataclasses import replace
    collapsed = replace(guidance,search=(first[0],first[1],first[0]+1,first[1]+1))
    return (
        ("UNSUPPORTED", image, guidance, "GEOMETRY_CHANGE", "UNSUPPORTED_CAPABILITY"),
        ("AMBIGUOUS", uniform, guidance, "COLOR_CHANGE", "SAMPLES_INDISTINGUISHABLE"),
        ("CROP_ESCAPE", touching, guidance, "COLOR_CHANGE", "REGION_TOUCHES_GUIDE_BORDER"),
        ("LOCK_SEED", image, conflicts, "COLOR_CHANGE", "GUIDE_CONFLICT"),
        ("TOO_NARROW", image, collapsed, "COLOR_CHANGE", "SEARCH_MUST_HAVE_CONTEXT"),
    )


def attached_fixtures():
    """Keep exact #183 failure and vary shape/lighting, attachment side and thickness."""
    controls = (
        ("ORIGINAL_157", "WAVES", "DARK", "SHADE", "TEAL", (100,39,108,49),(98,45)),
        ("RIGHT_TAB", "CROP", "COPPERED", "MIXED", "LILAC", (89,45,107,53),(87,46)),
        ("LEFT_TAB", "FRINGE", "LIGHT", "SHADE", "TEAL", (12,39,29,49),(28,40)),
        ("TOP_BRIDGE", "WAVES", "SILVER", "MIXED", "LILAC", (68,12,74,28),(72,30)),
        ("BROAD_RIGHT", "FRINGE", "DARK", "MIXED", "TEAL", (85,47,113,70),(90,47)),
        ("ANGLED_LEFT", "WAVES", "COPPERED", "MIXED", "LILAC", (18,51,35,63),(34,45)),
    )
    for key, shape, tint, light, background, rect, point in controls:
        source, guide, expected, _ = fixture(shape,tint,light,background)
        ImageDraw.Draw(source).rectangle(rect, fill=source.getpixel(point))
        yield key, source, guide, expected


def connected_distractor_controls():
    reports = {}
    for key,source,guide,expected in attached_fixtures():
        # The v1 color decision remains observable here without running or admitting
        # a compositor. Both v1 and v2 use identical input, locks and color cues.
        raw = _anchored_region(source,guide,_validated_lock(source,guide))
        extra = ImageChops.subtract(raw,expected).histogram()[255]
        if not extra:
            raise RuntimeError(f"adversary never reached the legacy region: {key}")
        reports[key] = {"unverified_color_region_extra_pixels":extra,"variants":{}}
        for variant in PALETTES:
            answer = trial(source,guide,variant=variant)
            if (answer.status!="UNAVAILABLE" or answer.reason!="BOUNDARY_AMBIGUOUS"
                    or answer.preview_png is not None or answer.eligible_mask is not None):
                raise RuntimeError(f"attached distractor still eligible: {key}/{variant}/{answer.reason}")
            reports[key]["variants"][variant] = answer.reason
    if reports["ORIGINAL_157"]["unverified_color_region_extra_pixels"] != 157:
        raise RuntimeError("original adversarial control changed")
    return reports


def build_report():
    cases = []
    for shape,tint,light,background in product(SHAPES,TINTS,LIGHTS,BACKGROUNDS):
        source,guide,independent_truth,lock = fixture(shape,tint,light,background)
        variants = []
        for variant in PALETTES:
            answer = trial(source,guide,variant=variant)
            if answer.status!="REVIEW_ONLY" or answer.customer_release_authorized or answer.identity_verified:
                raise RuntimeError(f"unexpected trial outcome: {shape}/{tint}/{light}/{background}/{variant}: {answer.reason}")
            candidate = Image.frombytes("L",source.size,answer.eligible_mask)
            outside = ImageChops.subtract(candidate,independent_truth).histogram()[255]
            covered = ImageChops.multiply(candidate,independent_truth).histogram()[255]
            lock_overlap = ImageChops.multiply(candidate,lock).histogram()[255]
            total = independent_truth.histogram()[255]
            # An independent known reference, not the candidate's own predicted mask.
            if outside or lock_overlap or covered*100<95*total:
                raise RuntimeError(f"synthetic localization failed: {shape}/{tint}/{light}/{background}/{variant}")
            variants.append(answer.preview_digest)
            cases.append({"axes":[shape,tint,light,background],"variant":variant,"expected_pixels":total,
                "covered_pixels":covered,"false_positive_pixels":outside,"protected_mask_overlap":lock_overlap,
                "changed_inside":answer.changed_inside,"source_digest":answer.source_digest,
                "preview_digest":answer.preview_digest})
        if len(set(variants))!=len(PALETTES):
            raise RuntimeError("variants produced identical output")

    stops = {}
    for key,source,guidance,capability,reason in blocked_cases():
        answer = trial(source,guidance,capability=capability)
        if answer.status!="UNAVAILABLE" or answer.reason!=reason or answer.preview_png is not None:
            raise RuntimeError(f"expected stop not honored: {key}/{answer.reason}")
        stops[key] = reason

    digest = hashlib.sha256(json.dumps(cases,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return {"profile":PROFILE,"synthetic_only":True,"real_hair_validated":False,"phase_07_accepted":False,
        "distinct_fixture_count":len({case["source_digest"] for case in cases}),"previews":len(cases),
        "worst_coverage_percent":round(min(100*case["covered_pixels"]/case["expected_pixels"] for case in cases),3),
        "max_false_positive_pixels":max(case["false_positive_pixels"] for case in cases),
        "max_protection_overlap":max(case["protected_mask_overlap"] for case in cases),
        "stop_controls":stops,"attached_distractors":connected_distractor_controls(),"case_rows_sha256":digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args = parser.parse_args()
    output = json.dumps(build_report(),sort_keys=True,indent=2)+"\n"
    if args.check:
        if REPORT.read_bytes()!=output.encode():
            parser.exit(1,"Synthetic guided-color report does not match.\n")
        print("Pinned guided-color synthetic report verified.")
    else:
        print(output,end="")


if __name__ == "__main__":
    main()
