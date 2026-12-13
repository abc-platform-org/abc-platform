"""Local scoring on approved supplemental source photos, never owner uploads."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import urllib.request

import numpy as np
from PIL import Image,ImageOps

from segments import score

P=Path(__file__).resolve().parent
EXCLUDED={
 'blind_reference/public-pilot.cohort.v7.json':'cases',
 'internal_reference/cohort.v8.json':'cases',
 'real_contact_reference/sources.v18.json':'cases',
 'paired_skin_design/sources.v20.json':'sources',
 'portrait_contact/sources.v23.json':'cases',
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def details():
    input=(P/'sources.v24.json').read_bytes()
    rows=json.loads(input)['cases']
    deny=set()
    photographers=set()
    for path,key in EXCLUDED.items():
        m=json.loads((P.parent/path).read_text())
        for a in m[key]+m.get('controls',[]):
            deny.add(a['originalSha256'])
            if a.get('author'):
                photographers.add(a['author'].casefold())
    assets={row['originalSha256'] for row in rows}
    if (len(rows)!=3 or len({row['id'] for row in rows})!=3 or
        len(assets)!=3 or deny&assets or
        len({row['author'].casefold() for row in rows})!=3 or
        any(row['author'].casefold() in photographers or row['license'] not in {'CC-BY-2.0','CC-BY-SA-4.0'}
            for row in rows)):
        raise ValueError('RESOURCE_OR_PHOTOGRAPHER_OVERLAP')
    return rows,sha(input)


def make_inputs(root,prepared):
    rows,_=details()
    root.mkdir(parents=True,exist_ok=True)
    for row in rows:
        if row['source']!=row['id']+'.png' or not row['url'].startswith('https://upload.wikimedia.org/wikipedia/commons/'):
            raise ValueError('BAD_SOURCE_OR_FILENAME')
        dest=root/row['source']
        if not prepared:
            req=urllib.request.Request(row['url'],headers={'User-Agent':'ABC-Development-Reference/1.0'})
            with urllib.request.urlopen(req,timeout=30) as f:
                raw=f.read(16000001)
            if len(raw)>16000000 or sha(raw)!=row['originalSha256']:
                raise ValueError('ORIGINAL_BYTES_MISMATCH')
            im=ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB')
            im.thumbnail((768,768),Image.Resampling.LANCZOS)
            im.save(dest)
        if sha(dest.read_bytes())!=row['sha256']:
            raise ValueError('NORMALIZED_BYTES_MISMATCH')
    m=dict(cases=[{k:row[k] for k in ('id','source','sha256')} for row in rows])
    manifest=root/'inputs.v24.json'
    manifest.write_text(json.dumps(m,indent=2)+'\n')
    return manifest


def mask(shape, boxes):
    q=np.zeros(shape,bool)
    for x0,y0,x1,y1 in boxes:
        if not (0<=x0<=x1<shape[1] and 0<=y0<=y1<shape[0]):
            raise ValueError('BOX_OUT_OF_BOUNDS')
        q[y0:y1+1,x0:x1+1]=True
    return q


def assay(root,fields):
    m=make_inputs(root,True)
    rows,source_sha=details()
    raw=(P/'traces.v24.json').read_bytes()
    config=json.loads(raw)['cases']
    out=[]
    for row in rows:
        id=row['id']
        a=json.loads((fields/(id+'.json')).read_text())
        marks=config[id]
        if a['manifestSha256']!=sha(m.read_bytes()) or a['photoSha256']!=row['sha256']:
            raise ValueError('PHOTO_OR_FIELDS_MISMATCH')
        if a['status']!='FROZEN_FIELDS':
            out.append(dict(id=id,status=a['status'],reason=a['reason'],segmentsSkipped=len(marks['segments'])))
            continue
        shape=(a['height'],a['width'])
        if row['size']!=[shape[1],shape[0]]:
            raise ValueError('GEOMETRY_MISMATCH')
        def read(k):
            return np.frombuffer(base64.b64decode(a[k],validate=True),np.uint8).reshape(shape)
        alpha,locked=read('alpha'),read('lock')!=0
        if np.any(locked&(alpha>0)):
            raise ValueError('BASELINE_LOCK_BREACH')
        skin=mask(shape,marks['skin'])
        protected=mask(shape,marks['protected'])
        unresolved=mask(shape,marks['uncertain'])
        if np.any((skin&protected)|(skin&unresolved)|(protected&unresolved)):
            raise ValueError('DISAGREEING_REFERENCE')
        record=dict(id=id,role=row['role'],status=a['status'],
            markedSkin=int(skin.sum()),markedProtected=int(protected.sum()),markedUncertain=int(unresolved.sum()))
        for name,select in (('anyAlpha',alpha>0),('fractionalAlpha',(alpha>=26)&(alpha<243)),
                            ('opaqueAlpha',alpha>=243)):
            q=score(shape,marks['segments'],unresolved,skin|protected,select)
            q['skinProposed']=int((select&skin).sum())
            q['protectedNonScalpProposed']=int((select&protected).sum())
            record[name]=q
        out.append(record)
    return dict(id='ABC-L07-STRAND-SEGMENT-24',sourceSha256=source_sha,traceSha256=sha(raw),
        rows=out,releaseAccepted=False,customerPhoto=False,independentReview=False,physicalIphone=False,
        rendered=False,scoreMode='FROZEN_BASELINE_ONLY')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('local',type=Path)
    p.add_argument('--fetch',action='store_true')
    p.add_argument('--fields',type=Path)
    args=p.parse_args()
    if args.fetch and args.fields:
        p.error('Fetch first, run browser separately, then freeze score')
    if args.fields:
        print(json.dumps(assay(args.local,args.fields),indent=2))
    else:
        print(make_inputs(args.local,not args.fetch))
