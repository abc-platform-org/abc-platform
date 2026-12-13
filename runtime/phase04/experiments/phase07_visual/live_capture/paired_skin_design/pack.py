"""Matched design-only examples: exact synthetic strands on real CC0 skin.

No v18/v7 photo enters, no owner photo, no network during generation/scoring.
The observed semitransparent hair in customer photos is not claimed here.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import urllib.request
import numpy as np
from PIL import Image, ImageOps
import PIL

P=Path(__file__).resolve().parent
SIZE=40
Y,X=np.mgrid[:SIZE,:SIZE].astype(np.float32)
def digest(a):return hashlib.sha256(a).hexdigest()
def filehash(f):return digest(f.read_bytes())

def sources():
    d=json.loads((P/"sources.v20.json").read_text())["sources"]
    existing=[("blind_reference/public-pilot.cohort.v7.json","cases"),("real_contact_reference/sources.v18.json","cases"),
              ("internal_reference/cohort.v8.json","cases")]
    bar=set()
    for name,k in existing:
        m=json.loads((P.parent/name).read_text())
        bar.update(r["originalSha256"] for r in m[k]+m.get("controls",[]))
    ids={r["originalSha256"] for r in d}
    if len(ids)!=len(d) or ids&bar or any(r["license"]!="CC0-1.0" for r in d):
        raise ValueError("SPLIT_OR_RIGHTS_COLLISION")
    return d

def freeze(read_root,s,prepared):
    p=read_root/(s["id"]+".png")
    if not prepared:
        req=urllib.request.Request(s["original"],headers={"User-Agent":"ABC-Development-Reference/1.0"})
        with urllib.request.urlopen(req,timeout=25) as f:b=f.read(35_000_001)
        if len(b)>35_000_000 or digest(b)!=s["originalSha256"]:
            raise ValueError("INPUT_MISMATCH")
        im=ImageOps.exif_transpose(Image.open(io.BytesIO(b))).convert("RGB")
        im.thumbnail((640,640),Image.Resampling.LANCZOS);im.save(p)
    if filehash(p)!=s["frameSha256"]:raise ValueError("FROZEN_RASTER_MISMATCH")
    im=Image.open(p).convert("RGB")
    if im.size!=(s["width"],s["height"]):raise ValueError("GEOMETRY_MISMATCH")
    return im

def rgb_to_linear(v):
    x=np.asarray(v,dtype=np.float32)/255
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)

def linear_to_rgb(x):
    x=np.clip(x,0,1)
    return np.rint(np.where(x<=.0031308,12.92*x,1.055*x**(1/2.4)-.055)*255).astype(np.uint8)

def variants(patch,seed):
    # Same original patch and geometry in the two arms. Negative arm has
    # pigment/shadow texture, NOT foreground. Never train on v18 for contrast.
    rng=np.random.default_rng(seed)
    B=rgb_to_linear(patch)
    A=np.zeros((SIZE,SIZE),np.float32)
    for j in range(5):
        anchor=3+j*7+rng.uniform(-2,2)
        path=anchor+rng.uniform(-.30,.45)*(Y-13)+1.9*np.sin(Y/rng.uniform(3,9))
        band=np.clip(1-abs(X-path)/rng.uniform(.82,1.9),0,1)*np.clip((rng.uniform(21,39)-Y)*.55,0,1)
        opacity=rng.uniform(.30,.96)
        A=1-(1-A)*(1-band*opacity)
    # A known opaque bit above the contact strip, independently measurable.
    A[:2,4:36]=1.
    t=((seed%6)+1)/7
    hair=np.array([.036+.36*t,.026+.22*t,.017+.15*t],np.float32)
    F=np.clip(hair*(1+.34*np.cos(X/3.5+Y/11))[...,None],0,1)
    positive=linear_to_rgb(A[...,None]*F+(1-A[...,None])*B)
    # mimic line-shaped shadows with the same placement; compositing target
    # here remains skin. In-between forward evidence can overlap in real data.
    shadow=linear_to_rgb(B*(1-(A*.39)[...,None]))
    classes=np.zeros(A.shape,np.uint8)
    classes[A==0]=1;classes[(A>=.07)&(A<.96)]=2;classes[A>=.96]=3
    classes[(A>0)&(A<.07)]=4
    return positive,shadow,A,classes

def scaled_patch(img,box):
    l,t,r,b=box
    if not 0<=l<r<=img.width or not 0<=t<b<=img.height or min(r-l,b-t)<14:
        raise ValueError("PATCH_GEOMETRY")
    return np.asarray(img.crop(tuple(box)).resize((SIZE,SIZE),Image.Resampling.LANCZOS))

def run(root,prepared=False,emit=None):
    rows=[]; all_hashes=set()
    if emit:emit.mkdir(parents=True,exist_ok=True)
    for j,s in enumerate(sources()):
        im=freeze(root,s,prepared)
        for ix,v in enumerate(s["patches"]):
            crop=scaled_patch(im,v["box"])
            for k in range(6):
                seed=20031+j*600+ix*100+k
                plus,shadow,alpha,classes=variants(crop,seed)
                token=digest(plus.tobytes()+shadow.tobytes()+alpha.tobytes())
                if token in all_hashes:raise ValueError("DUPLICATE_AUGMENTATION_PAIR")
                all_hashes.add(token)
                counts={str(code):int((classes==code).sum()) for code in range(1,5)}
                if sum(counts.values())!=SIZE*SIZE or min(counts.values())<2:
                    raise ValueError("INCOMPLETE_LAYER_CLASSES")
                rows.append(dict(source=s["id"],partition=s["partition"],patch=ix+1,seed=seed,sha256=token,positiveCounts=counts,
                                 hardNegativeBare=SIZE*SIZE))
                if emit:np.savez_compressed(emit/f'assay-{s["id"]}-{ix+1}-{k}.npz',
                    positive=plus,negative=shadow,alpha=alpha,classes=classes,sameSource=crop)
    return {"id":"ABC-L07-PAIRED-SKIN-DESIGN-20",
        "status":"DESIGN_PACK_READY_NOT_TRAINED", "sources":len({x["source"] for x in rows}),
        "distinctPatches":len({(x["source"],x["patch"]) for x in rows}),"matchedPairs":len(rows),
        "positivePixels":{str(k):sum(x["positiveCounts"][str(k)] for x in rows) for k in range(1,5)},
        "hardNegativePixels":sum(x["hardNegativeBare"] for x in rows),
        "pairsPerSourcePartition":{key:sum(r["partition"]==key for r in rows)
                                   for key in ("design","calibration","challenge")},
        "independentReview":False,"physicalIphone":False,"modelTrained":False,"releaseAccepted":False,
        "pairs":rows}

if __name__=="__main__":
    if PIL.__version__!="13.0.0":raise SystemExit("Pillow 13.0.0 required")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path);p.add_argument("--prepared",action="store_true")
    p.add_argument("--emit-design",type=Path)
    a=p.parse_args();a.root.mkdir(parents=True,exist_ok=True)
    print(json.dumps(run(a.root,a.prepared,a.emit_design),indent=2))
