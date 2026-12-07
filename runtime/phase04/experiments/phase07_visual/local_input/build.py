"""Package a loopback engineering run, not an iPhone photo-delivery mechanism."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from ..guided_hair_trials import fixture

HERE=Path(__file__).resolve().parent
VERSION="ABC-L07-LOCAL-FILE-ENG-0.1.0"


def build(output):
    output.mkdir(parents=True,exist_ok=True)
    fixtures=output/"fixtures"
    fixtures.mkdir(exist_ok=True)
    assets={}
    for suffix,mime,codec in (("png","image/png","PNG"),("jpg","image/jpeg","JPEG")):
        image,guide,*_=fixture("CROP","DARK","SHADE","TEAL")
        file=fixtures/f"ABC-synthetic.{suffix}"
        if suffix=="jpg":
            image.save(file,format=codec,quality=96,subsampling=0,optimize=False)
        else:
            image.save(file,format=codec)
        assets[sha256(file.read_bytes()).hexdigest()]={"mime":mime,"width":image.width,
            "height":image.height,"guidance":asdict(guide)}
    payload=json.dumps({"version":VERSION,"assets":assets},sort_keys=True,separators=(",",":")).replace("<","\\u003c")
    engine=(HERE.parent/"live_device"/"engine.mjs").read_text().replace("export function ","function ")
    intake=(HERE/"intake.mjs").read_text().replace("export function ","function ").replace("export const ","const ")
    controls=(HERE/"ui.js").read_text()
    doc=(HERE/"index.html").read_text().replace("@@DATA@@",payload).replace("@@ENGINE@@",engine).replace("@@INTAKE@@",intake).replace("@@CONTROLS@@",controls)
    (output/"index.html").write_bytes(doc.encode("utf-8"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    build(parser.parse_args().output)
