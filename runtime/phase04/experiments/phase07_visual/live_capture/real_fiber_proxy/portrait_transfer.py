"""Compare v22 frozen proxy scores with marked contacts on v18 portraits.

No labels are supplied to the detector; no capture or product engine is changed.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from replay import MARGIN, continuations, ridge

V18 = '89b9b215191afefc3070e1045a91d451efb1599597e7aacf382000cc8e929c54'
V22 = Path(__file__).with_name('replay.v22.json')


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verified(root, name, expected):
    if Path(name).name != name:
        raise ValueError('UNSAFE_PATH')
    path = root/name
    if digest(path)!=expected:
        raise ValueError('V18_RASTER_MISMATCH')
    return Image.open(path)


def transfer(manifest):
    if digest(manifest)!=V18:
        raise ValueError('MANIFEST_MISMATCH')
    rows=json.loads(manifest.read_text())['cases']
    record=json.loads(V22.read_text())
    frozen=record['frozenThresholds']
    result=[]
    for q in rows:
        if q['expected']=='withhold':
            # Pure optical scorer has no subject/face gate, do not count these as passed.
            continue
        photo=verified(manifest.parent,q['source'],q['sha256']).convert('RGB')
        native=photo.size
        photo.thumbnail((384,384),Image.Resampling.LANCZOS)
        local=ridge(np.asarray(photo))
        outputs={}
        for k,score in [('point',local.max(axis=0)),('path',continuations(local))]:
            m=score>=frozen[k]
            m[:MARGIN]=m[-MARGIN:]=False
            m[:,:MARGIN]=m[:,-MARGIN:]=False
            outputs[k]=np.asarray(Image.fromarray(m).resize(native,Image.Resampling.NEAREST))
        labels=np.asarray(verified(manifest.parent,q['mask'],q['maskSha256']).convert('L'))
        merged=dict(id=q['id'],mixed=int((labels==2).sum()),bare=int((labels==1).sum()))
        for k,m in outputs.items():
            merged[k]={n:int((m&(labels==i)).sum())
                       for n,i in [('bareProposed',1),('mixedProposed',2),('uncertainProposed',4)]}
        result.append(merged)
    return dict(id='ABC-L07-REAL-FIBER-22-TRANSFER',inputSha256=V18,
                proxyReplaySha256=digest(V22),frozenThresholds=frozen,
                tracking='DEVELOPMENT_ONLY_NOT_CAPTURE',independentReview=False,
                rendered=False,routedInStudio=False,releaseAccepted=False, results=result)


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('manifest',type=Path)
    print(json.dumps(transfer(a.parse_args().manifest),indent=2))
