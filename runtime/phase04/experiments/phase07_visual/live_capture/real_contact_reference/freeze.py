"""Freeze source images and disjoint sparse reference classes outside Git."""
import argparse
import io
import json
import hashlib
from pathlib import Path
from urllib.request import urlopen, Request
import PIL
from PIL import Image, ImageDraw, ImageOps
import numpy as np

P=Path(__file__).resolve().parent
CLASSES={"bare":1,"mixed":2,"opaque":3,"uncertain":4}
def digest(bytes_):
    return hashlib.sha256(bytes_).hexdigest()

def rasterize(size, shapes):
    h,w=size[1],size[0]
    masks={}
    for typ,code in CLASSES.items():
        flat=Image.new("1",size)
        d=ImageDraw.Draw(flat)
        for shape in shapes.get(typ,[]):
            if len(shape)<2 or any(not 0<=x<w or not 0<=y<h for x,y in shape):
                raise ValueError("invalid annotation coordinates")
            if len(shape)==2:d.line(tuple(map(tuple,shape)),fill=1)
            else:d.polygon(tuple(map(tuple,shape)),fill=1)
        masks[code]=np.array(flat)
    if np.any(np.stack([masks[i] for i in (1,2,3)]).sum(axis=0)>1):
        raise ValueError("disagreement between determinate labels")
    # Visual ambiguity can be placed broadly and then refined with sparse
    # determinate marks, but never counted as either foreground or skin.
    out=np.zeros((h,w),dtype=np.uint8)
    for code in (4,1,2,3):out[masks[code]]=code
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path);p.add_argument("--prepared",action="store_true")
    a=p.parse_args()
    if PIL.__version__!="13.0.0": raise ValueError("Pillow 13.0.0 required")
    cohorts=[json.loads((P.parent/name).read_text()) for name in
             ("blind_reference/public-pilot.cohort.v7.json","internal_reference/cohort.v8.json")]
    reserved={r["originalSha256"] for m in cohorts for r in m["cases"]+m.get("controls",[])}
    shapes=json.loads((P/"regions.v18.json").read_text())["cases"]
    rows=[];seen=set()
    a.out.mkdir(parents=True,exist_ok=True)
    for s in json.loads((P/"sources.v18.json").read_text())["cases"]:
        key=s["id"];original=s["originalSha256"]
        if original in reserved or original in seen:raise ValueError("colliding cohort source digest")
        seen.add(original)
        photo=a.out/f"{key}.png";mask=a.out/f"{key}-contact-mask.png"
        if not a.prepared:
            request=Request(s["original"],headers={"User-Agent":"ABC-Research-Freeze/1.0"})
            with urlopen(request,timeout=25) as f:raw=f.read(35_000_001)
            if len(raw)>35_000_000 or digest(raw)!=original:raise ValueError("original file mismatch")
            img=ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
            img.thumbnail((640,640),Image.Resampling.LANCZOS);img.save(photo)
        if digest(photo.read_bytes())!=s["frameSha256"]:raise ValueError("normalized frame mismatch")
        im=Image.open(photo)
        if im.size!=(s["width"],s["height"]):raise ValueError("raster geometry mismatch")
        labels=rasterize(im.size,shapes.get(key,{}))
        counts={str(code):int((labels==code).sum()) for code in range(5)}
        if s["expected"]=="portrait" and any(counts[str(code)]<10 for code in range(1,5)):
            raise ValueError("missing development classes")
        Image.fromarray(labels).save(mask)
        rows.append(dict(id=key,expected=s["expected"],source=photo.name,sha256=s["frameSha256"],
                         mask=mask.name,maskSha256=digest(mask.read_bytes()),counts=counts))
    (a.out/"contact-inputs.v18.json").write_text(json.dumps({"cases":rows},indent=2)+"\n")

if __name__=="__main__":
    main()
