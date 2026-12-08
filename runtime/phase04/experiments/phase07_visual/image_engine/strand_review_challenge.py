"""Replay the exact pinned ridge challenge against synthetic semantic witnesses."""
from base64 import b64decode,b64encode
from hashlib import sha256
import json
import subprocess
import sys
import numpy as np
from strand_ridge import locate_strand_hints
from strand_single_frame_challenge import CASES, HERE, ROI, guides, make_scene, score

def as64(a):
    return b64encode(a.tobytes()).decode("ascii")

def main():
    samples=json.loads(subprocess.check_output([sys.executable,str(HERE/"portrait_benchmark.py")],text=True))
    ref=next(r for r in samples if r["name"]=="light")
    h,w=ref["height"],ref["width"]
    src=np.frombuffer(b64decode(ref["rgb"]),dtype=np.uint8).reshape(h,w,3)
    frozen=json.loads((HERE/"strand-ridge.synthetic.v1.json").read_text())["rows"]
    if tuple(x["case"] for x in frozen)!=CASES:raise ValueError("frozen case manifest mismatch")
    rows=[]
    for name,row in zip(CASES,frozen,strict=True):
        rgb,truth=make_scene(src,name)
        guide=guides((h,w)); l,t,r,b=ROI
        if name=="MIRROR_HOLDOUT":
            guide=tuple(np.ascontiguousarray(g[:,::-1]) for g in guide)
            l,r=w-r,w-l
        region=(slice(t,b),slice(l,r))
        hints=locate_strand_hints(rgb,*guide)
        match=sha256(rgb.tobytes()).hexdigest()==row["frame_sha256"] and all(row[k]==v for k,v in score(hints,truth,region).items())
        if not match:raise ValueError("frozen frame or ridge proposal drift")
        w2,h2=r-l,b-t
        labels=np.where(truth==255,1,np.where(truth==0,2,3)).astype(np.uint8)
        args=dict(case=name,width=w2,height=h2,rgb=as64(rgb[region]),hint=as64(hints[region]),
                  envelope=as64(guide[0][region]),locked=as64(guide[2][region]),labels=as64(labels[region]))
        checked=json.loads(subprocess.check_output(["node",str(HERE/"strand_review_probe.mjs")],
                                                     text=True,input=json.dumps(args)))
        rows.append(dict(case=name,frame_sha256=row["frame_sha256"],
            before_protected=row["hints_protected"],before_mixed=row["hints_mixed"],
            baseline_opaque=row["opaque"],before_opaque=row["hints_opaque"],**checked))
    print(json.dumps(dict(scope="SYNTHETIC_ORACLE_REVIEW_ONLY",production_gate="NO_GO",rows=rows,
        independent_human_review=False,customer_release_authorized=False,phase_07_accepted=False),indent=2))
if __name__=="__main__":
    main()
