"""Recreate sparse operator-marked development masks, never release evidence."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import urllib.request
from PIL import Image, ImageDraw, ImageOps
import PIL

P = Path(__file__).resolve().parent
sha = lambda b: hashlib.sha256(b).hexdigest()

def raster(raw):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    img.thumbnail((640, 640), Image.Resampling.LANCZOS)
    return img

def marks(size, annotations):
    # Codes: zero=unlabeled; 48=skin, 96=visible fringe, 144=opaque hair,
    # 24=explicitly ambiguous. Thin hair is marked by sparse one-pixel slices.
    result = Image.new("L", size)
    for name, code in (("uncertain",24),("skin",48),("strand",96),("core",144)):
        layer = Image.new("1", size)
        d = ImageDraw.Draw(layer)
        for shape in annotations.get(name, []):
            if any(not 0<=x<size[0] or not 0<=y<size[1] for x,y in shape):
                raise ValueError("mark out of bounds")
            if len(shape)==2:
                d.line(tuple(tuple(p) for p in shape), fill=1)
            elif len(shape)>2:
                d.polygon(tuple(tuple(p) for p in shape), fill=1)
            else:
                raise ValueError("invalid mark shape")
        a = result.load()
        b = layer.load()
        for y in range(size[1]):
            for x in range(size[0]):
                if b[x,y]:
                    if a[x,y] not in (0,24,code):
                        raise ValueError("conflicting determinate labels")
                    a[x,y] = code
    return result

def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("output", type=Path)
    arg.add_argument("--prepared", action="store_true", help="Use PNGs in output, subject to exact raster hash")
    opt = arg.parse_args()
    if PIL.__version__ != "13.0.0":
        raise ValueError("Pillow 13.0.0 required for frozen raster")
    cohort = json.loads((P/"cohort.v8.json").read_text())
    holdout = json.loads((P.parent/"blind_reference/public-pilot.cohort.v7.json").read_text())
    reserved = {row["originalSha256"] for row in holdout["cases"]}
    opt.output.mkdir(parents=True, exist_ok=True)
    cases=[]
    for c in cohort["cases"]:
        if c["originalSha256"] in reserved:
            raise ValueError("independent pilot must not enter development cohort")
        key=c["id"]
        source=opt.output/f"{key}.png"
        mask=opt.output/f"{key}-mask.png"
        if not opt.prepared:
            request=urllib.request.Request(c["original"],headers={"User-Agent":"ABC-development-replay/1.0"})
            with urllib.request.urlopen(request,timeout=30) as f:
                raw=f.read(30*1024*1024+1)
            if sha(raw) != c["originalSha256"]:
                raise ValueError("unexpected source bytes")
            raster(raw).save(source)
        if sha(source.read_bytes()) != c["frameSha256"]:
            raise ValueError("unexpected prepared bytes")
        result=marks(Image.open(source).size,c["annotations"])
        counts={str(i): result.histogram()[i] for i in (0,24,48,96,144)}
        if c["expected"]=="portrait" and any(counts[str(i)]==0 for i in (24,48,96,144)):
            raise ValueError("portrait must include every reference class")
        result.save(mask)
        cases.append(dict(id=key,expected=c["expected"],variant="native",
                         source=source.name,sha256=c["frameSha256"],labels=counts,
                         mask=mask.name,maskSha256=sha(mask.read_bytes())))
    (opt.output/"inputs.v8.json").write_text(json.dumps({"cases":cases},indent=2)+"\n")

if __name__ == "__main__":
    main()
