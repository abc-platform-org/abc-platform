"""Prepare and score the internal evaluation cohort, never train on its labels."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import urllib.request
from urllib.parse import urlparse
import numpy as np
from PIL import Image, ImageOps

P=Path(__file__).resolve().parent
sys.path.insert(0,str(P.parent/'strand_segment'))
from segments import score

OLD=('blind_reference/public-pilot.cohort.v7.json','internal_reference/cohort.v8.json',
     'real_contact_reference/sources.v18.json','paired_skin_design/sources.v20.json',
     'portrait_contact/sources.v23.json','strand_segment/sources.v24.json')
SCOPES={'CC-BY-SA-2.0','CC-BY-SA-3.0','CC-BY-SA-4.0','PD-USGov-Congress'}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def dicts(x):
    if isinstance(x,dict):
        yield x
        for v in x.values():
            yield from dicts(v)
    if isinstance(x,list):
        for v in x:
            yield from dicts(v)


def cohort():
    b=(P/'sources.v28.json').read_bytes()
    rows=json.loads(b)['cases']
    earlier={a.get('originalSha256') for name in OLD
             for a in dicts(json.loads((P.parent/name).read_text())) if 'originalSha256' in a}
    earlier_authors={a['author'].casefold() for name in OLD
             for a in dicts(json.loads((P.parent/name).read_text())) if isinstance(a.get('author'),str)}
    if earlier & {r['originalSha256'] for r in rows}:
        raise ValueError('OVERLAP_WITH_PREVIOUS_COHORT')
    for k in ('originalSha256','sha256','id','capture'):
        if len({r[k] for r in rows})!=len(rows):
            raise ValueError('DUPLICATE_SOURCE')
    for r in rows:
        if (r['license'] not in SCOPES or r['author'].casefold() in earlier_authors or
            r['intendedUse']!='LOCAL_INTERNAL_EVALUATION_ONLY' or
            urlparse(r['url']).hostname!='upload.wikimedia.org' or
            urlparse(r['url']).scheme!='https' or r['source']!=r['id']+'.png'):
            raise ValueError('SOURCE_NOT_ADMITTED')
    return rows,sha(b)


def inputs(root,fetch=False):
    rows,_=cohort()
    root.mkdir(parents=True,exist_ok=True)
    for r in rows:
        p=root/r['source']
        if fetch:
            req=urllib.request.Request(r['url'],headers={'User-Agent':'ABC-Development-Reference/1.0'})
            with urllib.request.urlopen(req,timeout=20) as f:
                b=f.read(12000001)
            if len(b)>12000000 or sha(b)!=r['originalSha256']:
                raise ValueError('UNPINNED_ORIGINAL')
            im=ImageOps.exif_transpose(Image.open(io.BytesIO(b))).convert('RGB')
            im.thumbnail((768,768),Image.Resampling.LANCZOS)
            im.save(p)
        if sha(p.read_bytes())!=r['sha256']:
            raise ValueError('FRAME_HASH_MISMATCH')
    out=root/'inputs.v28.json'
    out.write_text(json.dumps(dict(cases=[{k:r[k] for k in ('id','source','sha256')} for r in rows]),indent=2)+'\n')
    return out


def boxmask(shape,boxes):
    out=np.zeros(shape,bool)
    for x,y,X,Y in boxes:
        if not (0<=x<=X<shape[1] and 0<=y<=Y<shape[0]):
            raise ValueError('REGION_OUTSIDE_FRAME')
        out[y:Y+1,x:X+1]=True
    return out


def evaluate(root,fields):
    sources,sources_sha=cohort()
    pinned=sha(inputs(root).read_bytes())
    labelbytes=(P/'labels.v28.json').read_bytes()
    labels=json.loads(labelbytes)['cases']
    if set(labels)!={r['id'] for r in sources}:
        raise ValueError('LABEL_SET_MISMATCH')
    out=[]
    for src in sources:
        ident=src['id']
        raw=json.loads((fields/(ident+'.json')).read_text())
        ref=labels[ident]
        if raw['manifestSha256']!=pinned or raw['photoSha256']!=src['sha256']:
            raise ValueError('UNBOUND_BROWSER_EVIDENCE')
        row=dict(id=ident,role=src['role'],status=raw['status'])
        if raw['status']!='FROZEN_FIELDS':
            row['reason']=raw['reason']
            out.append(row)
            continue
        shape=raw['height'],raw['width']
        if list(reversed(shape))!=src['size']:
            raise ValueError('FRAME_SIZE_MISMATCH')
        def decode(k):
            return np.frombuffer(base64.b64decode(raw[k],validate=True),np.uint8).reshape(shape)
        alpha,locked=decode('alpha'),decode('lock')!=0
        if np.any(locked&(alpha>0)):
            raise ValueError('LOCK_BREACH')
        masks={k:boxmask(shape,ref[k]) for k in ('litSkin','shadedSkin','protected','uncertain')}
        if np.max(sum(x.astype(int) for x in masks.values()))>1:
            raise ValueError('DISAGREEING_LABELS')
        row['marks']={k:int(v.sum()) for k,v in masks.items()}
        negative=masks['litSkin']|masks['shadedSkin']|masks['protected']
        def counts(a):
            modes={}
            for key,proposed in (('any',a>0),('fractional',(a>=26)&(a<243))):
                s=score(shape,ref['segments'],masks['uncertain'],negative,proposed)
                modes[key]=dict(segments=s['segments'],proposed={k:int((v&proposed).sum()) for k,v in masks.items()})
            return modes
        row.update(counts(alpha))
        if 'variants' in raw:
            row['frozenV26']={}
            for mode,value in raw['variants'].items():
                if 'reason' in value:
                    row['frozenV26'][mode]=dict(withheld=value['reason'])
                    continue
                a=np.frombuffer(base64.b64decode(value['alpha'],validate=True),np.uint8).reshape(shape)
                if np.any(locked&(a>0)):
                    raise ValueError('V26_ORIGINAL_LOCK_BREACH')
                row['frozenV26'][mode]=counts(a)
        out.append(row)
    positives=[r for r in out if r['role']=='visible-contact-positive' and r['status']=='FROZEN_FIELDS'
               and sum(q['scoreableSamples'] for q in r['fractional']['segments'])>=10]
    return dict(id='ABC-L07-INDEPENDENT-PHOTO-REFERENCE-28',sourcesSha256=sources_sha,
                labelsSha256=sha(labelbytes),rows=out,eligiblePositives=len(positives),
                admission='LOCAL_PILOT_MINIMUM_MET' if len(positives)>=2 else 'UNDERPOWERED_POSITIVE_COHORT',
                physicallyMeasuredAlpha=False,independentReviewer=False,releaseAccepted=False,
                trainingAllowed=False,routedInStudio=False,rendered=False)


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('local',type=Path)
    a.add_argument('--fetch',action='store_true')
    a.add_argument('--fields',type=Path)
    q=a.parse_args()
    if q.fetch and q.fields:
        a.error('Prepare and export before scoring')
    print(json.dumps(evaluate(q.local,q.fields),indent=2) if q.fields else inputs(q.local,q.fetch))
