"""Reproducible synthetic compositing; strict source-level holdout, no user images."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
# Crop coordinates selected on untouched synthetic sources, before any fit or output.
# Original choppy/fringe fixture is deliberately not labeled by this synthetic overlay generator.
CROPS={"light":(130,137,182,167),"curl":(155,139,179,156),"portrait-fixture":(228,63,287,91)}
SPLITS={"train":("light",),"calibrate":("light",),"heldout":("curl","portrait-fixture")}
SPECS={
  "train":(("WARM_TRAIN",1,.90,4),("THIN_TRAIN",.8,1.,8),("WIDE_TRAIN",2.2,1.,12),
           ("DIM_TRAIN",1.2,.69,22),("SKIN_TRAIN",1.1,.95,18),("CLEAN_TRAIN",0,1.,2)),
  "calibrate":(("CAL_LOW",1.1,.72,32),("CAL_CROSS",1.6,.9,36),("SKIN_CAL",1.2,.89,44),
               ("CLEAN_CAL",0,.83,60)),
  "heldout":(("FINE",.9,1.,101),("DIM",1.2,.67,107),("CROSS",1.5,.93,113),
             ("WARM",1.4,1.,127),("WIDE",2.3,1.04,131),("SKIN_MARK",1.2,.89,141),
             ("CLEAN",0,1.,151),("AMBIGUOUS_TWIN",.9,1.,101)),
}
NEG={"SKIN_TRAIN","CLEAN_TRAIN","SKIN_CAL","CLEAN_CAL","SKIN_MARK","CLEAN","AMBIGUOUS_TWIN"}

def load_sources():
    return {r["name"]:r for r in json.loads(subprocess.check_output(
        [sys.executable,str(HERE/"portrait_benchmark.py")],text=True))}

def create_scene(source,spec):
    name,radius,light,seed=spec
    src=source["name"]
    w,h=source["width"],source["height"]
    data=b64decode(source["rgb"])
    rgb=np.frombuffer(data,np.uint8).reshape(h,w,3)
    l,t,r,b=CROPS[src]
    y,x=np.indices((h,w))
    rng=np.random.default_rng(seed)
    bend=rng.uniform(1.0,3.5)*np.sin((y-t)/rng.uniform(6,13)+rng.uniform(-1,1))
    a=l+.23*(r-l)+rng.uniform(-.15,.24)*(y-t)+bend
    u=l+.63*(r-l)+rng.uniform(-.30,.12)*(y-t)-bend*.65
    if "CROSS" in name:
        a=l+.25*(r-l)+.55*(y-t)+bend*.48
        u=l+.78*(r-l)-.55*(y-t)
    support=(y>=t-7)&(y<b+5)
    if "SKIN" in name:
        support=(y>=t-3)&(y<b)
    dist=np.minimum(abs(x-a),abs(x-u))
    alpha=np.rint(255*np.where(support,np.clip(radius+.6-dist,0,1),0)).astype(np.uint8)
    if not radius:alpha.fill(0)
    color=np.array([132,98,79] if "WARM" in name else [87,61,48])
    if "SKIN" in name:color=np.array([108,70,60])
    part=alpha[...,None]/255.
    frame=np.ascontiguousarray(np.rint(((1-part)*rgb+part*color)*light).clip(0,255).astype(np.uint8))
    alpha=alpha.copy()
    if name in NEG:alpha.fill(0)
    region=(slice(t,b),slice(l,r))
    return dict(id=f"{src}/{name}",source=src,case=name,
        source_sha256=sha256(data).hexdigest(),frame_sha256=sha256(frame.tobytes()).hexdigest(),
        truth_sha256=sha256(alpha[region].tobytes()).hexdigest(),roi_xyxy=(l,t,r,b),
        rgb=frame,truth=alpha[region],region=region)

def cohort(split,sources):
    return [create_scene(sources[src],v) for src in SPLITS[split] for v in SPECS[split]]
