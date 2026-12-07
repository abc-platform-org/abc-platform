"""Bundle source RGB + input guides only. Expected outputs are hashes, never images."""
import argparse
import base64
from dataclasses import asdict, replace
from itertools import product
import json
from pathlib import Path

from ..guided_hair_color import PALETTES, trial
from ..guided_hair_trials import (
    BACKGROUNDS, LIGHTS, SHAPES, TINTS, attached_fixtures, blocked_cases, fixture,
)

HERE = Path(__file__).resolve().parent
VERSION = "ABC-L07-LIVE-DEVICE-0.1.0"
SERVE_KEYS = ("CROP-DARK-SHADE-TEAL", "FRINGE-SILVER-MIXED-LILAC", "ORIGINAL_157", "BROAD_RIGHT", "MISSING_CONTOUR")


def case(key, image, guide, capability="COLOR_CHANGE"):
    results = {}
    for variant in PALETTES:
        result = trial(image,guide,capability=capability,variant=variant)
        results[variant] = {"status":result.status,"reason":result.reason,
            "digest":result.preview_digest,"changed_inside":result.changed_inside}
    return {"key":key,"width":image.width,"height":image.height,"capability":capability,
            "rgb_b64":base64.b64encode(image.tobytes()).decode("ascii"),
            "guidance":asdict(guide),"expected":results}


def build_cases():
    cases = {}
    for axes in product(SHAPES,TINTS,LIGHTS,BACKGROUNDS):
        image, guide, _, _ = fixture(*axes)
        key = "-".join(axes)
        cases[key] = case(key,image,guide)
    for key,image,guide,_ in attached_fixtures():
        cases[key] = case(key,image,guide)
    for key,image,guide,capability,_ in blocked_cases():
        cases[key] = case(key,image,guide,capability)
    image,guide,_,_ = fixture("CROP","DARK","SHADE","TEAL")
    cases["MISSING_CONTOUR"] = case("MISSING_CONTOUR",image,replace(guide,independent_contour=()))
    return cases


def build_html(cases):
    source = (HERE/"engine.mjs").read_text(encoding="utf-8").replace("export function ","function ")
    controls = (HERE/"ui.js").read_text(encoding="utf-8")
    chosen = {"version":VERSION,"cases":{key:cases[key] for key in SERVE_KEYS}}
    # Use a non-executable JSON script node, escaping markup delimiters first.
    data = json.dumps(chosen,separators=(",",":"),sort_keys=True).replace("<","\\u003c")
    return ((HERE/"index.html").read_text(encoding="utf-8")
        .replace("@@DATA@@",data).replace("@@ENGINE@@",source).replace("@@CONTROLS@@",controls))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--corpus",action="store_true")
    args=parser.parse_args()
    cases=build_cases()
    content=json.dumps(cases,separators=(",",":"),sort_keys=True) if args.corpus else build_html(cases)
    args.output.write_bytes(content.encode("utf-8"))


if __name__=="__main__":
    main()
