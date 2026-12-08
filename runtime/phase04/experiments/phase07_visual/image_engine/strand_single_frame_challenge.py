"""Synthetic single-frame candidate with text-only evidence and an all-case gate."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import numpy as np
from strand_ridge import POLICY, locate_strand_hints

HERE=Path(__file__).resolve().parent
# Guide rectangles and cutoffs fixed before inference. Only the bottom ROI is
# scored, and no path-specific labelled pixels are passed as guide seeds.
ROI=(126,139,186,172)
CASES=("CLEAN","FINE","MEDIUM","WIDE","FINE_DIM","WIDE_DIM",
       "CURVED_HOLDOUT","CROSS_HOLDOUT","WARM_HOLDOUT","MIRROR_HOLDOUT",
       "SKIN_MARK_NEGATIVE","CONNECTED_MARK_NEGATIVE")
NEGATIVES={"CLEAN","SKIN_MARK_NEGATIVE","CONNECTED_MARK_NEGATIVE"}

def guides(shape):
    corridor=np.zeros(shape,dtype=np.uint8)
    seed=corridor.copy()
    excluded=corridor.copy()
    corridor[99:173,112:197]=1
    seed[99:102,114:163]=1
    excluded[:99,:]=1
    excluded[173:,:]=1
    return corridor,seed,excluded

def make_scene(base,label):
    h,w=base.shape[:2]
    y,x=np.indices((h,w))
    a=122+.38*(y-100)+2*np.sin(y/15)
    b=142+.44*(y-100)+3*np.sin(y/17)
    rho=1.7
    light=.78 if label.endswith("DIM") else 1.
    color=np.array([91,64,52])
    if "FINE" in label:rho=.85
    if "WIDE" in label:rho=3.
    if label=="CURVED_HOLDOUT":a=125+.27*(y-100)+5*np.sin((y-99)/11)
    if label=="CROSS_HOLDOUT":a,b=121+.62*(y-100),156-.23*(y-100)
    if label=="WARM_HOLDOUT":color=np.array([153,100,77])
    support=(y>=85)&(y<=177)
    if label=="SKIN_MARK_NEGATIVE":
        support=(y>143)&(y<167);rho=1.4
    if label=="CONNECTED_MARK_NEGATIVE":
        support=(y>=99)&(y<=175);rho=1.4
    dist=np.minimum(abs(x-a),abs(x-b))
    alpha=np.rint(255*np.where(support,np.clip(rho+.60-dist,0,1),0)).astype(np.uint8)
    if label=="CLEAN":alpha.fill(0)
    if label=="MIRROR_HOLDOUT":
        base,alpha=base[:,::-1],alpha[:,::-1]
    rgb=(base*(255.-alpha[...,None])+color*alpha[...,None])/255.
    # A skin mark can have the same RGB and geometry as a dark strand. Its
    # separate semantic label is deliberately withheld from the algorithm.
    truth=np.zeros_like(alpha) if label in NEGATIVES else alpha
    return np.ascontiguousarray(np.rint(rgb*light).clip(0,255).astype(np.uint8)),truth

def score(selected,truth,region):
    a=truth[region];mask=selected[region]>0
    pure=a==255
    return dict(opaque=int(pure.sum()),hints_opaque=int((mask&pure).sum()),
                hints_mixed=int((mask&(a>0)&~pure).sum()),hints_protected=int((mask&(a==0)).sum()))

def adjudicate(rows):
    if tuple(r["case"] for r in rows)!=CASES:
        return "NO_GO"
    for r in rows:
        names=("opaque","hints_opaque","hints_mixed","hints_protected")
        if any(type(r.get(k)) is not int or r[k]<0 for k in names):return "NO_GO"
        if r["hints_opaque"]>r["opaque"] or r["hints_mixed"] or r["hints_protected"]:return "NO_GO"
        if r["case"] in NEGATIVES and r["opaque"]!=0:return "NO_GO"
        if r["case"] not in NEGATIVES and (not r["opaque"] or 100*r["hints_opaque"]<85*r["opaque"]):
            return "NO_GO"
    return "PASS_SYNTHETIC_HINTS_ONLY"

def main():
    data=json.loads(subprocess.check_output([sys.executable,str(HERE/"portrait_benchmark.py")],text=True))
    ref=next(r for r in data if r["name"]=="light")
    raw=b64decode(ref["rgb"]);h,w=ref["height"],ref["width"]
    if (h,w)!=(480,320) or sha256(raw).hexdigest()!="13ccab5138bfc0a02f201d6b0ae97c3330ca75dd55b072b4cc5e5c5e96885368":
        raise ValueError("pinned photographic fixture changed")
    src=np.frombuffer(raw,dtype=np.uint8).reshape(h,w,3)
    rows=[]
    for case in CASES:
        rgb,truth=make_scene(src,case)
        guide=guides((h,w))
        l,t,r,b=ROI
        if case=="MIRROR_HOLDOUT":
            guide=tuple(np.ascontiguousarray(g[:,::-1]) for g in guide)
            l,r=w-r,w-l
        mask=locate_strand_hints(rgb,*guide)
        rows.append(dict(case=case,frame_sha256=sha256(rgb.tobytes()).hexdigest(),
            **score(mask,truth,(slice(t,b),slice(l,r)))))
    print(json.dumps(dict(scope="SYNTHETIC_SINGLE_FRAME_HINTS_ONLY",policy=POLICY,
        source_sha256=sha256(raw).hexdigest(),rows=rows,decision=adjudicate(rows),
        render_executed=False,customer_release_authorized=False,phase_07_accepted=False),indent=2))
if __name__=="__main__":
    main()
