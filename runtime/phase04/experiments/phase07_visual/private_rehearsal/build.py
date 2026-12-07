"""Assemble an offline privacy rehearsal with no user file intake."""
import argparse
import json
from pathlib import Path

from ..guided_hair_trials import attached_fixtures, fixture
from ..live_device.build import case

HERE = Path(__file__).resolve().parent
VERSION = "ABC-L07-PRIVATE-DEVICE-0.1.0"


def build():
    rgb, guide, *_ = fixture("CROP","DARK","SHADE","TEAL")
    key = "CROP-DARK-SHADE-TEAL"
    bad_key,bad_rgb,bad_guide,_ = next(item for item in attached_fixtures() if item[0]=="ORIGINAL_157")
    fixtures = {key:case(key,rgb,guide),bad_key:case(bad_key,bad_rgb,bad_guide)}
    payload = json.dumps({"version":VERSION,"cases":fixtures},sort_keys=True,separators=(",",":"))
    engine=(HERE.parent/"live_device"/"engine.mjs").read_text().replace("export function ","function ")
    lifecycle=(HERE/"session.mjs").read_text().replace("export function ","function ")
    return ((HERE/"index.html").read_text().replace("@@DATA@@",payload.replace("<","\\u003c"))
            .replace("@@ENGINE@@",engine).replace("@@SESSION@@",lifecycle)
            .replace("@@CONTROLS@@",(HERE/"ui.js").read_text()))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.write_bytes(build().encode("utf-8"))


if __name__=="__main__":
    main()
