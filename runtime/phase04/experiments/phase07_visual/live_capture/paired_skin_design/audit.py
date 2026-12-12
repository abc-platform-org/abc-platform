"""Check paired design data, not model quality."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

def run(records,patches):
    data=json.loads(records.read_text())
    result=dict(referencePairs=0,allPartitionedBySource=True,positiveMixedVeryLowContrast=0,
                positiveMixedPixels=0,shadowPixelsWithStrandLikeContrast=0,
                shadowPixelsWithContrast=0,hardNegativePixels=0)
    groups={}
    for row in data["pairs"]:
        S=row["source"];J=row["patch"];k=(row["seed"]-20031)%100
        group=row["partition"]
        if groups.setdefault(S,group)!=group:raise ValueError("SOURCE_PARTITION_LEAK")
        f=patches/f"assay-{S}-{J}-{k}.npz"
        with np.load(f,allow_pickle=False) as x:
            rgb,neg,a,base,labels=(x[y] for y in ("positive","negative","alpha","sameSource","classes"))
            packet=rgb.tobytes()+neg.tobytes()+a.tobytes()
            if hashlib.sha256(packet).hexdigest()!=row["sha256"]:raise ValueError("PAIR_DIGEST")
            expected=np.where(a==0,1,np.where(a<.07,4,np.where(a<.96,2,3)))
            if not np.array_equal(labels,expected):raise ValueError("UNBOUND_LAYER_LABELS")
        # Visible change vs the exact unedited reference patch. Strong skin
        # shadows with matching brightness changes are deliberately retained.
        plus=np.abs(rgb.astype(np.int16)-base).max(2)
        minus=np.abs(neg.astype(np.int16)-base).max(2)
        mixed=labels==2
        result["referencePairs"]+=1
        result["positiveMixedPixels"]+=int(mixed.sum())
        result["positiveMixedVeryLowContrast"]+=int((mixed&(plus<3)).sum())
        result["shadowPixelsWithContrast"]+=int((minus>=3).sum())
        lo,hi=np.quantile(plus[mixed],[.10,.90])
        result["shadowPixelsWithStrandLikeContrast"]+=int(((minus>=max(3,lo))&(minus<=hi)).sum())
        result["hardNegativePixels"]+=int(a.size)
    return dict(id="ABC-L07-PAIRED-SKIN-DESIGN-AUDIT-20",
                evidence="CONTROLLED_DESIGN_ONLY",modelTrained=False,releaseAccepted=False,counts=result)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("records","patches"):p.add_argument(k,type=Path)
    a=p.parse_args()
    print(json.dumps(run(a.records,a.patches),indent=2))
