"""Audit pinned single-frame proposals against exact synthetic forehead overlays."""
import argparse
from base64 import b64decode
from contextlib import ExitStack
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys
import mediapipe as mp
import numpy as np
from validate_segmentation import HERE, LOCK, make_segmenter
from segmentation_policy import fuse_masks

# Visually reviewed on the untouched, pinned fictional source; inside forehead
# only, excluding eyebrows and hairline. All coordinates are test data.
ROI = (126,139,186,172)
CASES = (("CLEAN",0,1.),("FINE",.85,1.),("MEDIUM",1.7,1.),
         ("WIDE",3.,1.),("FINE_DIM",.85,.78),("WIDE_DIM",3.,.78))

def scene(original,radius,light):
    h,w=original.shape[:2]
    y,x=np.indices((h,w))
    inside_path=(y>=85)&(y<=177)
    distance=np.minimum(abs(x-(122+.38*(y-100)+2*np.sin(y/15))),
                        abs(x-(142+.44*(y-100)+3*np.sin(y/17))))
    alpha=np.where(inside_path,np.clip(radius+.60-distance,0,1),0) if radius else np.zeros((h,w))
    alpha=np.rint(alpha*255).astype(np.uint8)
    strand=np.asarray([91,64,52],dtype=np.float32)
    mix=(original*(255.-alpha[...,None])+strand*alpha[...,None])/255.
    return np.ascontiguousarray(np.rint(mix*light).clip(0,255).astype(np.uint8)),alpha

def score(roi_alpha,proposal):
    opaque=roi_alpha==255
    mixed=(roi_alpha>0)&~opaque
    skin=roi_alpha==0
    if proposal is None:
        chosen=np.zeros(roi_alpha.shape,dtype=bool)
        locked=np.zeros_like(chosen)
    else:
        chosen=proposal["matte"]>0
        locked=proposal["locked"]>0
    return dict(opaque=int(opaque.sum()),mixed=int(mixed.sum()),skin=int(skin.sum()),
                proposed_opaque=int((chosen&opaque).sum()),proposed_mixed=int((chosen&mixed).sum()),
                proposed_skin=int((chosen&skin).sum()),model_locked_opaque=int((locked&opaque).sum()))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model-dir",type=Path,required=True)
    args=p.parse_args()
    if version("mediapipe")!=LOCK["runtime"]["mediapipe"]:raise ValueError("wrong pinned runtime")
    pinned=json.loads(subprocess.check_output([sys.executable,str(HERE/"portrait_benchmark.py")],text=True))
    ref=next(x for x in pinned if x["name"]=="light")
    h,w=ref["height"],ref["width"]
    ref_bytes=b64decode(ref["rgb"])
    original=np.frombuffer(ref_bytes,dtype=np.uint8).reshape(h,w,3)
    l,t,r,b=ROI
    results=[]
    with ExitStack() as stack:
        models=[make_segmenter(spec,args.model_dir,stack) for spec in LOCK["models"]]
        for name,radius,light in CASES:
            rgb,alpha=scene(original,radius,light)
            image=mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb)
            masks=[np.stack([c.numpy_view().copy().reshape(h,w) for c in model.segment(image).confidence_masks])
                   for model in models]
            diagnostic,proposal=fuse_masks(*masks)
            proposal_crop=None if proposal is None else {k:v[t:b,l:r] for k,v in proposal.items()}
            results.append(dict(case=name,frame_sha256=sha256(rgb.tobytes()).hexdigest(),
                                model_result=diagnostic["reason"],**score(alpha[t:b,l:r],proposal_crop)))
    print(json.dumps(dict(scope="SYNTHETIC_FOREHEAD_OVERLAY_ONLY",runtime=LOCK["runtime"],
        model_sha256={s["id"]:s["sha256"] for s in LOCK["models"]},
        original_sha256=sha256(ref_bytes).hexdigest(),roi_xyxy=ROI,rows=results,
        render_executed=False,customer_release_authorized=False,phase_07_accepted=False),indent=2))
if __name__=="__main__":
    main()
