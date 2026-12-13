"""Score dated, developer-marked real contacts; never vote on release."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image

def sha(b):
    return hashlib.sha256(b).hexdigest()

def diagnostic(labels, fields):
    alpha=fields["alpha"]
    lock=fields["lock"]
    if labels.shape!=alpha.shape or labels.shape!=lock.shape or (labels>4).any():
        raise ValueError("invalid score raster")
    if (lock&(alpha>0)).any():raise ValueError("camera lock violated by stored field")
    classes={k:labels==i for i,k in enumerate(("unmarked","bare","mixed","opaque","uncertain"))}
    effects={"untouched":alpha==0, "weak":(alpha>0)&(alpha<26),
             "fractional":(alpha>=26)&(alpha<243),"opaque":alpha>=243}
    matrix={k:{j:int((m&e).sum()) for j,e in effects.items()} for k,m in classes.items()}
    counts={k:int(m.sum()) for k,m in classes.items()}
    return dict(counts=counts,matrix=matrix,lockedMixed=int((lock&classes["mixed"]).sum()),
        bareProposed=int(((alpha>0)&classes["bare"]).sum()),
        opaqueMixed=int(((alpha>=243)&classes["mixed"]).sum()),
        usableFractionalMixed=int(((alpha>=26)&(alpha<243)&classes["mixed"]).sum()))

def run(manifest, side):
    raw=manifest.read_bytes()
    result=[]
    for c in json.loads(raw)["cases"]:
        ident=c["id"]
        ref=json.loads((side/(ident+".json")).read_text())
        if ref["photoSha256"]!=c["sha256"] or ref["manifestSha256"]!=sha(raw):
            raise ValueError("photo/manifest mismatch")
        state=dict(id=ident,expected=c["expected"],status=ref["status"],participant="INTERNAL_DEVELOPMENT",
                   frozenCounts=c["counts"])
        if ref["status"]!="FROZEN_FIELDS":
            result.append({**state,"reason":ref["reason"]});continue
        h,w=ref["height"],ref["width"]
        mask=manifest.parent/c["mask"]
        if mask.name!=c["mask"] or sha(mask.read_bytes())!=c["maskSha256"]:
            raise ValueError("reference digest mismatch")
        labels=np.asarray(Image.open(mask).convert("L"))
        for k,v in c["counts"].items():
            if int((labels==int(k)).sum())!=v:raise ValueError("count drift")
        q={k:np.frombuffer(base64.b64decode(ref[k],validate=True),dtype=np.uint8).reshape(h,w)
           for k in ("alpha","lock")}
        if not np.isin(q["lock"],(0,1)).all():raise ValueError("invalid lock bytes")
        q["lock"]=q["lock"]==1
        result.append({**state,"diagnostic":diagnostic(labels,q)})
    return dict(id="ABC-L07-REAL-CONTACT-18-REPLAY",inputSha256=sha(raw),independentReview=False,physicalIphone=False,
                routedInStudio=False,releaseAccepted=False,results=result)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path);p.add_argument("fields",type=Path)
    a=p.parse_args()
    print(json.dumps(run(a.manifest,a.fields),indent=2))
