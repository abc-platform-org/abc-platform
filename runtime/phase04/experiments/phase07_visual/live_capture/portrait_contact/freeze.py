"""Freeze licensed v23 sparse annotations and normalized local rasters."""
import argparse
import hashlib
import io
import json
import re
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw,ImageOps
import PIL

P = Path(__file__).resolve().parent
EXCLUDED = {
    'blind_reference/public-pilot.cohort.v7.json':'cases',
    'internal_reference/cohort.v8.json':'cases',
    'real_contact_reference/sources.v18.json':'cases',
    'paired_skin_design/sources.v20.json':'sources',
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source_manifest():
    data=json.loads((P/'sources.v23.json').read_text())
    out=data['cases']
    reserved=set()
    for file,key in EXCLUDED.items():
        x=json.loads((P.parent/file).read_text())
        reserved.update(r['originalSha256'] for r in x[key]+x.get('controls',[]))
    src={r['originalSha256'] for r in out}
    ids={r['id'] for r in out}
    if (len(src)!=6 or len(ids)!=6 or len(out)!=6 or src&reserved or
        len({r['frameSha256'] for r in out})!=6 or
        set(r['partition'] for r in out)!={'design','challenge'} or
        sum(r['partition']=='design' for r in out)!=3 or
        any(r['license']!='CC0-1.0' or not re.fullmatch(r'E3[1-6]',r['id']) for r in out)):
        raise ValueError('SOURCE_SPLIT_OR_RIGHTS')
    return out


def source_image(root,row,prepared):
    p=root/(row['id']+'.png')
    if not prepared:
        url=row['original']
        if not url.startswith('https://upload.wikimedia.org/wikipedia/commons/'):
            raise ValueError('NOT_ORIGINAL_HOST')
        req=urllib.request.Request(url,headers={'User-Agent':'ABC-Development-Reference/1.0'})
        with urllib.request.urlopen(req,timeout=30) as f: raw=f.read(25000001)
        if len(raw)>25000000 or sha(raw)!=row['originalSha256']:
            raise ValueError('RAW_SOURCE_MISMATCH')
        im=ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB')
        im.thumbnail((768,768),Image.Resampling.LANCZOS)
        im.save(p)
    if sha(p.read_bytes())!=row['frameSha256']:
        raise ValueError('NORMALIZED_SOURCE_MISMATCH')
    with Image.open(p) as im:
        if im.size!=(row['width'],row['height']):
            raise ValueError('SOURCE_GEOMETRY')
    return p


def label_image(size,regions):
    labels=np.zeros((size[1],size[0]),np.uint8)
    planes=[]
    for code,shape,description,coords in regions:
        if type(code) is not int or code not in range(1,6) or not description:
            raise ValueError('REGION_SCHEMA')
        box=Image.new('L',size)
        draw=ImageDraw.Draw(box)
        w,h=size
        if shape=='box':
            l,t,r,b=coords
            if not 0<=l<r<w or not 0<=t<b<h:
                raise ValueError('OUTSIDE_BOX')
            draw.rectangle(tuple(coords),fill=1)
        elif shape=='line':
            if len(coords)<2 or any(not (0<=x<w and 0<=y<h) for x,y in coords):
                raise ValueError('OUTSIDE_LINE')
            draw.line([tuple(v) for v in coords],fill=1,width=(3 if code==4 else 1))
        else:
            raise ValueError('INVALID_SHAPE')
        planes.append((code,np.asarray(box)>0))
    # Never relabel positively scored points with conflicting evidence. A
    # separately drawn uncertain band takes precedence over scored classes.
    for code,mask in planes:
        if code==4:
            continue
        if np.any(mask&(labels!=0)&(labels!=code)):
            raise ValueError('CONFLICTING_SCORED_ANNOTATIONS')
        labels[mask]=code
    for code,mask in planes:
        if code==4:
            labels[mask]=4
    return labels


def run(root,prepared):
    data=source_manifest()
    text=(P/'regions.v23.json').read_bytes()
    registry=json.loads(text)['cases']
    if set(registry)!={q['id'] for q in data}:
        raise ValueError('REGION_ID_MISMATCH')
    result=[]
    for row in data:
        photo=source_image(root,row,prepared)
        labels=label_image((row['width'],row['height']),registry[row['id']])
        count={str(i):int((labels==i).sum()) for i in range(6)}
        if min(count[k] for k in ('1','3','4','5'))<10:
            raise ValueError('INSUFFICIENT_LABEL_GROUP')
        mask=root/(row['id']+'-marks.png')
        Image.fromarray(labels).save(mask)
        result.append(dict(id=row['id'],partition=row['partition'],source=photo.name,
            sha256=row['frameSha256'],mask=mask.name,maskSha256=sha(mask.read_bytes()),counts=count))
    return dict(id='ABC-L07-PORTRAIT-CONTACT-23',annotationSha256=sha(text),cases=result)


if __name__=='__main__':
    if PIL.__version__!='13.0.0':
        raise SystemExit('Pillow 13.0.0 required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--prepared',action='store_true')
    a=p.parse_args()
    a.root.mkdir(parents=True,exist_ok=True)
    out=run(a.root,a.prepared)
    (a.root/'inputs.v23.json').write_text(json.dumps(out,indent=2)+'\n')
