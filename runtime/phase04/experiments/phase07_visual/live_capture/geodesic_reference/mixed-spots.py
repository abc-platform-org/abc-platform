"""Overlay plausible mixed visual samples without modifying determinate labels."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("v8", type=Path, help="Recreated v8 inputs manifest and rasters")
    a = p.parse_args()
    roots = Path(__file__).resolve().parent
    spots = json.loads((roots/"mixed-spots.v9.json").read_text())["cases"]
    old = json.loads(a.v8.read_text())
    for row in old["cases"]:
        src = a.v8.parent / row["source"]
        mask = a.v8.parent / row["mask"]
        if sha(src) != row["sha256"] or sha(mask) != row["maskSha256"]:
            raise ValueError("v8 input hash mismatch")
        img = Image.open(mask).convert("L")
        selection = Image.new("1", img.size)
        for x, y in spots.get(row["id"], []):
            if any(not 0<=i<img.width or not 0<=j<img.height for i,j in (x,y)):
                raise ValueError("invalid mixed marks")
            ImageDraw.Draw(selection).line((tuple(x),tuple(y)), fill=1)
        # Ambiguous and previously unmarked locations can become diagnostic
        # mixed samples; no skin, opaque hair or older fringe mark is relabeled.
        for i, j in zip(range(img.width*img.height),selection.get_flattened_data()):
            if j and img.getpixel((i%img.width,i//img.width)) in (0,24):
                img.putpixel((i%img.width,i//img.width),72)
        row["labels"]={str(k):img.histogram()[k] for k in (0,24,48,72,96,144)}
        if row["expected"]=="portrait" and row["labels"]["72"]<4:
            raise ValueError("not enough eligible contact samples")
        derived=mask.with_name(row["id"]+"-mixed.png")
        img.save(derived); row["mask"]=derived.name;row["maskSha256"]=sha(derived)
    a.v8.with_name("inputs.v9.json").write_text(json.dumps(old,indent=2)+chr(10))

if __name__=="__main__":
    main()
