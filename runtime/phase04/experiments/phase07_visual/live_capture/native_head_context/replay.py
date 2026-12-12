"""Compare frozen one-photo context/detail proposals, without recoloring."""
import argparse
import base64
import json
from pathlib import Path
import sys

import numpy as np

P = Path(__file__).resolve().parent
# Name this file differently from the immutable upstream replay during import.
import importlib.util
sys.path.insert(0, str(P.parent / 'strand_segment'))
spec=importlib.util.spec_from_file_location('frozen_v24', P.parent / 'strand_segment/replay.py')
frozen=importlib.util.module_from_spec(spec)
spec.loader.exec_module(frozen)
MODES=('headOnly','headAndDetail')


def result(photos,fields):
    baseline=frozen.assay(photos,fields)
    if baseline!=json.loads((P.parent/'strand_segment/replay.v24.json').read_text()):
        raise ValueError('BASELINE_V24_DRIFT')
    marks=json.loads((P.parent/'strand_segment/traces.v24.json').read_text())['cases']
    rows=[]
    for base in baseline['rows']:
        ident=base['id']
        if base['status']!='FROZEN_FIELDS':
            raise ValueError('BASELINE_V24_ELIGIBILITY_DRIFT')
        row=json.loads((fields/(ident+'.json')).read_text())
        shape=row['height'],row['width']
        def read(container,key):
            return np.frombuffer(base64.b64decode(container[key],validate=True),np.uint8).reshape(shape)
        lock=read(row,'lock')!=0
        boxes=row['viewBoxes']
        if set(boxes)!={'head','forehead'}:
            raise ValueError('VIEWS_MISSING')
        for box in boxes.values():
            x,y,w,h=(box[k] for k in ('x','y','width','height'))
            if any(type(q) is not int for q in (x,y,w,h)) or not (0<=x<x+w<=shape[1] and 0<=y<y+h<=shape[0]):
                raise ValueError('VIEWS_OUTSIDE_SOURCE')
        m=marks[ident]
        skin,protected,uncertain=(frozen.mask(shape,m[k]) for k in ('skin','protected','uncertain'))
        out=dict(id=ident,role=base['role'],geometry=boxes,modes={})
        for mode in MODES:
            variant=row['variants'][mode]
            if 'reason' in variant:
                out['modes'][mode]=dict(status='WITHHELD',reason=variant['reason'])
                continue
            alpha=read(variant,'alpha')
            if np.any((alpha>0)&(lock|(read(variant,'lock')!=0))):
                raise ValueError('LOCK_WRITE')
            out['modes'][mode]=dict(status='SCORED',rawProposalsBlockedByOriginalLock=variant['blocked'])
            for key,proposed in (('anyAlpha',alpha>0),('fractionalAlpha',(alpha>=26)&(alpha<243))):
                r=frozen.score(shape,m['segments'],uncertain,skin|protected,proposed)
                r['skinProposed']=int((skin&proposed).sum())
                r['protectedNonScalpProposed']=int((protected&proposed).sum())
                out['modes'][mode][key]=r
        rows.append(out)
    acceptance={}
    for mode in MODES:
        passes=[]
        for row in rows:
            r=row['modes'][mode]
            if r['status']!='SCORED':
                passes.append(False)
                continue
            a,f=r['anyAlpha'],r['fractionalAlpha']
            positive=row['role']=='fresh-eligible-positive'
            known=sum(s['scoreableSamples'] for s in f['segments'])
            found=sum(s['supportedSamples'] for s in f['segments'])
            passes.append(not (a['skinProposed'] or a['protectedNonScalpProposed'] or a['uncertainProposed'])
                          and (not positive or (known>0 and 100*found>=85*known)))
        acceptance[mode]=dict(passesByPhoto=passes,jointDevelopmentGate=all(passes))
    return dict(id='ABC-L07-NATIVE-HEAD-CONTEXT-26',baselineMatched=True,
                sourceSha256=baseline['sourceSha256'],traceSha256=baseline['traceSha256'],
                rows=rows,acceptance=acceptance,trained=False,rendered=False,
                independentReview=False,physicalIphone=False,routedInStudio=False,releaseAccepted=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('photos',type=Path)
    p.add_argument('fields',type=Path)
    a=p.parse_args()
    print(json.dumps(result(a.photos,a.fields),indent=2))
