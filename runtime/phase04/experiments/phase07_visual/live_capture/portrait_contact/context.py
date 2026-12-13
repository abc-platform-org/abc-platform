"""Same-frame color hypotheses for contact vs shadow; isolated diagnostic.

No annotated point is provided to either hypothesis or the camera pipeline.
Photo-level appearance is initialized solely from automatic semantic fields.
"""
import argparse
import base64
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from freeze import P, label_image, sha, source_manifest

V18='89b9b215191afefc3070e1045a91d451efb1599597e7aacf382000cc8e929c54'
CONFIG=dict(skinSeed=.78,hairSeed=.82,minimumSeeds=160,illuminationGap=.012,
            maxMixtureError=.035,minAlpha=.11,maxAlpha=.85,perPhotoContactRecall=.85)


def linear(image):
    s=np.asarray(image,dtype=np.float32)/255
    return np.where(s<=.04045,s/12.92,((s+.055)/1.055)**2.4)


def residual(x,b,d,lo,hi):
    """Closest bounded point on the physical line b + a*d."""
    t=np.clip(np.sum((x-b)*d,axis=-1)/np.maximum(1e-7,np.sum(d*d,axis=-1)),lo,hi)
    return np.sqrt(np.mean((x-b-t[...,None]*d)**2,axis=-1)),t


def hypothesis(pix, hair, skin, other, alpha, lock, face):
    shape=alpha.shape
    y,x=np.mgrid[:shape[0],:shape[1]]
    fx,fy,fw,fh=(face[k] for k in ('x','y','width','height'))
    scalp_zone=(x>fx-fw*.38)&(x<fx+fw*1.38)&(y>fy-fh*.7)&(y<fy+fh*.35)
    face_zone=(x>fx+fw*.10)&(x<fx+fw*.90)&(y>fy-fh*.22)&(y<fy+fh*.63)
    h=(hair>=CONFIG['hairSeed'])&(alpha>=237)&~lock&scalp_zone
    s=(skin>=CONFIG['skinSeed'])&(hair<.1)&face_zone
    z=np.zeros(shape,bool)
    meta=dict(hairSeeds=int(h.sum()),skinSeeds=int(s.sum()),eligibility=0)
    if min(h.sum(),s.sum())<CONFIG['minimumSeeds']:
        return z,{**meta,'reason':'INSUFFICIENT_SEMANTIC_SEEDS'}
    # Preserve different specular/shadowed values of the same person's hair by
    # deriving three robust foreground colors from automatically labeled scalp.
    v=pix[h]
    order=np.argsort(v.mean(axis=1),kind='stable')
    centers=np.stack([np.median(v[i],axis=0) for i in np.array_split(order,3)])
    sigma=float(np.clip(fw*.075,7,21))
    weight=gaussian_filter(s.astype(np.float32),sigma)
    eligible=face_zone&(weight>.045)&(other<.60)&(alpha<237)
    if not eligible.any():
        return z,{**meta,'reason':'NO_LOCAL_SKIN_REFERENCE'}
    base=np.stack([gaussian_filter(pix[...,i]*s,sigma)[eligible] for i in range(3)],axis=-1)
    base/=weight[eligible,None]
    observed=pix[eligible]
    # Skin shadow explanation permits tint as well as neutral dimming. Equal
    # appearance is explicitly unresolved rather than defaulting to hair.
    shade=np.min([residual(observed,base,-base*np.asarray(ch),0,.75)[0]
                  for ch in ((1.,1.,1.),(.84,1.,1.16),(1.16,1.,.84))],axis=0)
    mixture=np.min([residual(observed,base,f-base,CONFIG['minAlpha'],CONFIG['maxAlpha'])[0]
                    for f in centers],axis=0)
    z[eligible]=(mixture<CONFIG['maxMixtureError'])&((shade-mixture)>=CONFIG['illuminationGap'])
    return z,{**meta,'eligibility':int(eligible.sum()),'reason':'EVALUATED'}


def load_bytes(root, name, digest):
    if Path(name).name!=name:
        raise ValueError('UNSAFE_RASTER_PATH')
    b=(root/name).read_bytes()
    if sha(b)!=digest:
        raise ValueError('RASTER_MISMATCH')
    return root/name


def score(manifest,fields,external=False):
    raw=manifest.read_bytes()
    m=json.loads(raw)
    provenance={r['id']:r for r in source_manifest()} if not external else None
    registry_raw=(P/'regions.v23.json').read_bytes() if not external else None
    if not external and (m.get('annotationSha256')!=sha(registry_raw) or
        len(m['cases'])!=6 or {z['id'] for z in m['cases']}!=set(provenance)):
        raise ValueError('FROZEN_ANNOTATION_OR_ID_MISMATCH')
    if external and sha(raw)!=V18:
        raise ValueError('NOT_FIXED_V18')
    out=[]
    for row in m['cases']:
        id=row['id']
        if not external and (id not in provenance or row['partition']!=provenance[id]['partition'] or
                             row['sha256']!=provenance[id]['frameSha256']):
            raise ValueError('PHOTO_PROVENANCE_MISMATCH')
        record=json.loads((fields/(id+'.json')).read_text())
        if record['manifestSha256']!=sha(raw) or record['photoSha256']!=row['sha256']:
            raise ValueError('FIELDS_PROVENANCE_MISMATCH')
        z=dict(id=id,partition=row.get('partition','v18'),status=record['status'],
            markedContacts=row['counts']['2'],markedSkin=row['counts']['1'],
            markedProtected=row['counts'].get('5',0),markedUnresolved=row['counts']['4'])
        out.append(z)
        if record['status']!='FROZEN_FIELDS':
            z['reason']=record['reason']
            continue
        p=load_bytes(manifest.parent,row['source'],row['sha256'])
        pix=linear(Image.open(p).convert('RGB'))
        h,w=pix.shape[:2]
        def unpack(k):
            return np.frombuffer(base64.b64decode(record[k],validate=True),np.uint8).reshape(h,w)
        a,lk=unpack('alpha'),unpack('lock')!=0
        if (a[lk]!=0).any():
            raise ValueError('BASELINE_LOCK_VIOLATION')
        pred, detail=hypothesis(pix, *(unpack(k)/255. for k in ('hair','skin','other')),a,lk,record['face'])
        labels=np.asarray(Image.open(load_bytes(manifest.parent,row['mask'],row['maskSha256'])).convert('L'))
        if labels.shape!=(h,w) or any(int((labels==int(k)).sum())!=v for k,v in row['counts'].items()):
            raise ValueError('ANNOTATION_GEOMETRY_OR_COUNTS')
        if not external and not np.array_equal(labels,label_image((w,h),json.loads(registry_raw)['cases'][id])):
            raise ValueError('STORED_LABELS_DIFFER_FROM_FROZEN_TRACES')
        def diagnostic(selected):
            return dict(skin=int((selected&(labels==1)).sum()),
                contact=int((selected&(labels==2)).sum()),opaque=int((selected&(labels==3)).sum()),
                unresolved=int((selected&(labels==4)).sum()),protected=int((selected&(labels==5)).sum()))
        z.update(baselineAny=diagnostic(a>0),baselineFractional=diagnostic((a>=26)&(a<243)),
            alternative=diagnostic(pred),lockedAlternative=diagnostic(pred&lk),support=detail)
    return out


def report(rows):
    held=[r for r in rows if r['partition']=='challenge']
    usable=[r for r in held if r['status']=='FROZEN_FIELDS' and r['markedContacts']>0]
    error=sum(r['alternative']['skin']+r['alternative']['protected']
              for r in held if r['status']=='FROZEN_FIELDS')
    unresolved=sum(r['alternative']['unresolved'] for r in held if r['status']=='FROZEN_FIELDS')
    present=len({r['id'] for r in usable})>=2 and all(
        r['alternative']['contact']>=CONFIG['perPhotoContactRecall']*r['markedContacts'] for r in usable)
    return dict(eligibleMarkedChallengeImages=len({r['id'] for r in usable}),minimumChallengeImages=2,
                heldMarkedSkinOrProtectedProposals=error,heldUnresolvedProposals=unresolved,
                noHeldPositiveCoverage=(not usable),
                result='DEVELOPMENT_GATE_PASS' if present and not (error or unresolved) else 'DEVELOPMENT_GATE_NOT_MET')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest',type=Path)
    p.add_argument('fields',type=Path)
    p.add_argument('--v18-manifest',type=Path)
    p.add_argument('--v18-fields',type=Path)
    a=p.parse_args()
    if bool(a.v18_fields)!=bool(a.v18_manifest):
        p.error('Use both v18 paths together')
    rows=score(a.manifest,a.fields)
    print(json.dumps(dict(id='ABC-L07-PORTRAIT-CONTACT-23',protocol=CONFIG,
        photoManifestSha256=sha(a.manifest.read_bytes()),verdict=report(rows),
        freshDevelopment=rows,fixedV18=score(a.v18_manifest,a.v18_fields,True) if a.v18_manifest else None,
        rendered=False,productLocksUntouched=True,independentReview=False,physicalIphone=False,releaseAccepted=False),indent=2))
