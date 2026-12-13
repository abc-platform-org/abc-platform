"""Compare pre-lock classification offline, with no rendering or adoption."""
import argparse
import base64
import json
from pathlib import Path
import sys
import hashlib
from PIL import Image
import numpy as np
from contact import prelock

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def run(a):
    rows=[]
    for c in json.loads(a.manifest.read_text())["cases"]:
        ref=json.loads((a.fields/(c["id"]+".json")).read_text())
        if ref["manifestSha256"]!=sha(a.manifest) or ref["photoSha256"]!=c["sha256"]:
            raise ValueError("SOURCE_OR_FIELD_MISMATCH")
        if ref["status"]!="FROZEN_FIELDS":
            rows.append(dict(id=c["id"],status="WITHHELD",reason=ref["reason"]));continue
        src=a.manifest.parent/c["source"]
        if sha(src)!=c["sha256"]:raise ValueError("SOURCE_RASTER_MISMATCH")
        photo=Image.open(src).convert("RGB")
        w,h=photo.size
        def ras(k):
            return np.frombuffer(base64.b64decode(ref[k],validate=True),dtype=np.uint8).reshape(h,w)
        fields={k:ras(k)/255. for k in ("hair","skin","other","alpha")}
        fields["lock"]=ras("lock")>0
        q=prelock(photo,fields,ref["face"])
        # No result is allowed to unlock the legacy matte. Compare lab-only
        # counterfactual recovery against the old mask.
        proposal=q["alpha"]>0
        old=fields["alpha"]>=.10
        locked=fields["lock"]
        mask=a.manifest.parent/c["mask"]
        if sha(mask)!=c["maskSha256"]:raise ValueError("SCORE_REFERENCE_MISMATCH")
        labels=np.asarray(Image.open(mask).convert("L"))
        skin=labels==48;strand=labels==96
        rows.append(dict(id=c["id"],status="COMPARED",skin=int(skin.sum()),strand=int(strand.sum()),
           baselineSkin=int((old&skin).sum()),baselineStrand=int((old&strand).sum()),
           matchedBeforeTopology=q["matched"],rootedProposals=q["rooted"],
           extraSkin=int((proposal&~old&skin).sum()),extraStrand=int((proposal&~old&strand).sum()),
           extraLockedSkin=int((proposal&locked&skin).sum()),extraLockedStrand=int((proposal&locked&strand).sum()),
           markedStrandHeldUncertain=int((q["ambiguous"]&~old&strand).sum())))
    return dict(id="ABC-L07-PRELOCK-ROOTED-17",inputSha256=sha(a.manifest),evidence="MASK_COUNTERFACTUAL_ONLY",
                productionLockUnchanged=True,routedInStudio=False,independentReview=False,physicalIphone=False,
                releaseAccepted=False,results=rows)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path);p.add_argument("fields",type=Path)
    print(json.dumps(run(p.parse_args()),indent=2))
