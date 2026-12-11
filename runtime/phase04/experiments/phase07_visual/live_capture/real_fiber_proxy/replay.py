"""Real hair-over-skin optical proxy; not a portrait or release evaluator."""
import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter

P = Path(__file__).resolve().parent
DIRECTIONS = [(0,1),(1,1),(1,0),(1,-1),(0,-1),(-1,-1),(-1,0),(-1,1)]
SCALES = (.75,1.25,2.0)
STEPS = 5
MARGIN = 20
GATE = .85


def ridge(rgb):
    """Rotation-aware dark-line evidence; no face coordinates or labels."""
    s = np.asarray(rgb, dtype=np.float32)/255
    linear = np.where(s<=.04045, s/12.92, ((s+.055)/1.055)**2.4)
    v = np.log(np.maximum(linear @ np.array([.2126,.7152,.0722],np.float32),.003))
    planes = []
    for scale in SCALES:
        yy = gaussian_filter(v,scale,order=(2,0))
        xx = gaussian_filter(v,scale,order=(0,2))
        xy = gaussian_filter(v,scale,order=(1,1))
        one=[]
        for dy,dx in DIRECTIONS:
            d=dy*dy+dx*dx
            tangent=(dy*dy*yy+dx*dx*xx+2*dy*dx*xy)/d
            normal=(dx*dx*yy+dy*dy*xx-2*dy*dx*xy)/d
            one.append(np.maximum(0,normal-1.25*np.abs(tangent))*scale**2)
        planes.append(one)
    return np.max(planes,axis=0)


def look(a, dy, dx):
    """Read neighbor in direction (dy, dx), with explicit zero fill at borders."""
    h,w=a.shape
    buf=np.zeros_like(a)
    y0,y1=max(0,-dy),min(h,h-dy)
    x0,x1=max(0,-dx),min(w,w-dx)
    buf[y0:y1,x0:x1]=a[y0+dy:y1+dy,x0+dx:x1+dx]
    return buf


def continuations(local, count=STEPS):
    """Two-way path support through aligned evidence, not a broad pixel unlock.

    Each step allows one 45-degree turn; the weakest evidence bounds the path.
    No skin probability, nearest-root threshold or ground-truth anchor is used.
    Returns only an orientation score; it does not reconstruct strand alpha.
    """
    best=local.copy()
    for _ in range(count):
        best=np.stack([np.minimum(local[i],look(np.maximum.reduce(
            [best[(i-1)%8],best[i],best[(i+1)%8]]),dy,dx))
                       for i,(dy,dx) in enumerate(DIRECTIONS)])
    return np.max(np.minimum(best,np.roll(best,4,axis=0)),axis=0)


def verified(root,row,key):
    path=root/(row['id']+'-'+key+'.png')
    item=row[key]
    b=path.read_bytes()
    if len(b)!=item['bytes'] or hashlib.sha256(b).hexdigest()!=item['sha256']:
        raise ValueError('RASTER_HASH_OR_LENGTH')
    return Image.open(io.BytesIO(b))


def collect(root, row):
    photo, binary = (verified(root,row,k) for k in ('image','mask'))
    m=np.asarray(binary.convert('L'))
    if photo.size!=binary.size or not np.isin(m,(0,255)).all():
        raise ValueError('MASK_NOT_BINARY_OR_NOT_ALIGNED')
    photo=photo.convert('RGB')
    photo.thumbnail((384,384),Image.Resampling.LANCZOS)
    if min(photo.size)<2*MARGIN+10:
        raise ValueError('TOO_SMALL')
    labels=np.asarray(binary.convert('L').resize(photo.size, Image.Resampling.BOX))
    # Intermediate values are caused by resizing a binary reference, not known alpha.
    hair=labels>=230
    # Keep zero-positive or sub-resolution masks as negative controls.
    # Nonzero fringe never becomes a bare-skin label.
    support=labels>0
    distance=distance_transform_edt(~support) if support.any() else np.full(hair.shape,np.inf)
    valid=np.zeros_like(hair,bool)
    valid[MARGIN:-MARGIN,MARGIN:-MARGIN]=True
    bare=valid&(labels==0)&(distance>1.5)
    close=bare&(distance<=9)
    thin=hair&(distance_transform_edt(hair)<2)
    local=ridge(np.asarray(photo))
    return dict(id=row['id'],partition=row['partition'],valid=valid,bare=bare,
                near=close,hair=valid&hair,thin=valid&thin,
                unclear=valid&~hair&~bare,point=np.max(local,axis=0),path=continuations(local))


def calibrated(rows,k):
    mx=max(float(np.max(row[k][row['bare']],initial=0))
           for row in rows if row['partition']=='calibration')
    return float(np.nextafter(np.float32(mx),np.float32(np.inf)))


def score(row,k,threshold):
    selected=(row[k]>=threshold)&row['valid']
    seen=distance_transform_edt(~selected)<=1 if selected.any() else np.zeros_like(selected)
    def cnt(mask):
        return int(np.sum(mask))
    # Diagnostic upper bound: use this image's labels to find the least strict
    # cut compatible with *its own* zero-bare maximum. Not inference or tuning.
    fatal=np.max(row[k][row['bare']],initial=np.float32(0))
    oracle=(row[k]>fatal)&row['valid']
    oracle_near=(distance_transform_edt(~oracle)<=1) if oracle.any() else np.zeros_like(oracle)
    return dict(thinOracleUpperBound=cnt(row['thin']&oracle_near), hair=cnt(row['hair']),exact=cnt(row['hair']&selected),coveredWithin1px=cnt(row['hair']&seen),
                thin=cnt(row['thin']),thinCoveredWithin1px=cnt(row['thin']&seen),
                bare=cnt(row['bare']),bareProposed=cnt(row['bare']&selected),
                nearBare=cnt(row['near']),nearBareProposed=cnt(row['near']&selected),
                uncertainProposed=cnt(row['unclear']&selected))


def cohort(path):
    data=json.loads(path.read_text())
    rr=data['cases']
    if len(rr)!=16 or len({r['id'] for r in rr})!=16 or len({r['image']['sha256'] for r in rr})!=16:
        raise ValueError('SOURCE_LEAK_OR_BAD_SIZE')
    if sum(r['partition']=='calibration' for r in rr)!=8 or sum(r['partition']=='challenge' for r in rr)!=8:
        raise ValueError('PARTITION_SIZE')
    return rr


def run(root, source):
    specs=cohort(source)
    calibration = [collect(root,x) for x in specs if x['partition']=='calibration']
    frozen = {k:calibrated(calibration,k) for k in ('point','path')}
    challenge = [collect(root,x) for x in specs if x['partition']=='challenge']
    result=[]
    for r in calibration+challenge:
        result.append(dict(id=r['id'],partition=r['partition'],
                           thinScoreable=bool(r['thin'].any()),
                           **{k:score(r,k,v) for k,v in frozen.items()}))
    def pass_rows(k,s):
        return sum(z[k]['thin']>0 and not z[k]['bareProposed'] and
            z[k]['thinCoveredWithin1px']>=GATE*z[k]['thin'] for z in result if z['partition']==s)
    return dict(id='ABC-L07-REAL-FIBER-22',domain='DERMOSCOPY_BINARY_OPTICAL_PROXY',
                manifestSha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                frozenThresholds=frozen,minimumThinRecall=GATE,
                passing={k:{s:pass_rows(k,s) for s in ('calibration','challenge')} for k in frozen},
                results=result,trained=False,physicalIphone=False,customerPortrait=False,
                subjectIndependenceVerified=False,alphaGroundTruth=False,routedInStudio=False,releaseAccepted=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('rasters',type=Path)
    a=p.parse_args()
    print(json.dumps(run(a.rasters,P/'sources.v22.json'),indent=2))
