"""Train a small experimental classifier on distinct CC0 development sources.

Its probabilities are class evidence, not physical alpha. Frozen v18 labels
are read only after predictions; no product locks or renderer are changed.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, distance_transform_edt
import sklearn
from sklearn.ensemble import ExtraTreesClassifier

P=Path(__file__).resolve().parent
DESIGN_SHA="0ac45b3f13b211b5fbb3b0f4c1c016f6839e833f1df0d76dc787c3551bf6e1cf"
EVAL_SHA="89b9b215191afefc3070e1045a91d451efb1599597e7aacf382000cc8e929c54"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def feature_planes(picture):
    """Photometric and texture features; no coordinates, labels, or skin mask."""
    v=np.asarray(picture,dtype=np.float32)/255
    R,G,B=v.transpose(2,0,1)
    Y=.2126*R+.7152*G+.0722*B
    floor=np.maximum(.13,Y)
    output=[Y,(R-G)/floor,(G-B)/floor]
    for s in (1.0,2.8,5.4):
        mu=gaussian_filter(Y,s)
        N=np.maximum(.1,mu)
        grad1=gaussian_filter(Y,s,order=(1,0))
        grad2=gaussian_filter(Y,s,order=(0,1))
        a=gaussian_filter(Y,s,order=(2,0))
        c=gaussian_filter(Y,s,order=(0,2))
        b=gaussian_filter(Y,s,order=(1,1))
        # The two eigenvalues of the local Hessian describe thin directional
        # structures without needing to assume strands are dark or vertical.
        disc=np.sqrt((a-c)**2+4*b*b)
        output.extend(((Y-mu)/N,np.hypot(grad1,grad2)/N,(a+c+disc)/N,(a+c-disc)/N))
    return np.stack(output,axis=-1).astype(np.float32)

def read_raster(root,row,key,digest_key):
    path=root/row[key]
    if Path(row[key]).name!=row[key] or sha(path.read_bytes())!=row[digest_key]:
        raise ValueError("RASTER_IDENTITY_MISMATCH")
    return Image.open(path)

def assert_separation(train,test):
    reserved=json.loads((P.parent/"blind_reference/public-pilot.cohort.v7.json").read_text())
    actual=json.loads((P.parent/"internal_reference/cohort.v8.json").read_text())
    develop=json.loads((P.parent/"real_contact_reference/sources.v18.json").read_text())
    train_ids={r["id"]:r for r in actual["cases"] if r["id"] in ("D01","D03","D05") and r["license"]=="CC0-1.0"}
    test_ids={r["id"]:r for r in develop["cases"]}
    if set(train_ids)!={"D01","D03","D05"}:raise ValueError("TRAINING_RIGHTS_OR_SCOPE")
    for cohort,ids,digest_key in ((train,train_ids,"frameSha256"),(test,test_ids,"frameSha256")):
        if set(x["id"] for x in cohort)!=set(ids):raise ValueError("COHORT_ID_MISMATCH")
        if any(x["sha256"]!=ids[x["id"]][digest_key] for x in cohort):raise ValueError("UNPINNED_FRAME")
    lock={x["originalSha256"] for x in reserved["cases"]+reserved["controls"]}
    t={x["originalSha256"] for x in train_ids.values()}
    e={x["originalSha256"] for x in test_ids.values()}
    if t&e or (t|e)&lock:raise ValueError("COHORT_COLLISION")

def sample(data,root):
    out=[]
    rng=np.random.default_rng(13)
    for r in data:
        rgb=read_raster(root,r,"source","sha256").convert("RGB")
        m=np.asarray(read_raster(root,r,"mask","maskSha256").convert("L"))
        # Use only the three compatible marked classes from v9. Score v18
        # uncertainty separately and never sample it as either positive/negative.
        x=feature_planes(rgb);parts=[]
        for code,y in [(48,0),(72,1),(144,2)]:
            coords=np.flatnonzero(m==code)
            if len(coords)<4:raise ValueError("MISSING_TRAIN_CLASS")
            subset=np.sort(rng.choice(coords,min(600,len(coords)),replace=False))
            q=x.reshape(-1,x.shape[-1])[subset]
            parts.append((q,np.full(len(q),y,dtype=np.int8)))
        X=np.concatenate([v[0] for v in parts]);Y=np.concatenate([v[1] for v in parts])
        out.append((r["id"],X,Y))
    return out

def fit(parts):
    x=np.concatenate([v[1] for v in parts]);y=np.concatenate([v[2] for v in parts])
    m=ExtraTreesClassifier(n_estimators=72,max_depth=12,min_samples_leaf=3,
                            class_weight="balanced",random_state=341,n_jobs=1)
    return m.fit(x,y)

def calibration(parts):
    # Leave out whole source portraits, never random pixels. An uncalibratable
    # model is deliberately allowed to abstain on every unresolved pixel.
    checks=[]
    for j,(ident,x,y) in enumerate(parts):
        model=fit([r for i,r in enumerate(parts) if i!=j])
        p=model.predict_proba(x)
        checks.append((ident,p[:,1],y))
    thresholds=np.r_[np.linspace(.45,.99,28),1.01]
    cut=float(next(t for t in thresholds if all(not ((p>=t)&(y==0)).any() for _,p,y in checks)))
    joint=[float(t) for t in thresholds if all(not ((p>=t)&(y==0)).any() and
         100*((p>=t)&(y==1)).sum()>=85*(y==1).sum() for _,p,y in checks)]
    return cut,(min(joint) if joint else None),[dict(id=i,skin=int((y==0).sum()),mixed=int((y==1).sum()),
        mixedProposed=int(((y==1)&(p>=cut)).sum()),skinProposed=int(((y==0)&(p>=cut)).sum())) for i,p,y in checks]

def candidate_fields(rgb,model,ref,cut):
    W,H=rgb.size;face=ref["face"]
    def unpack(k):
        return np.frombuffer(base64.b64decode(ref[k],validate=True),dtype=np.uint8).reshape(H,W)
    alpha=unpack("alpha");lock=unpack("lock")!=0
    h=unpack("hair")/255.
    other=unpack("other")/255.
    y,x=np.mgrid[:H,:W]
    fx,fy,fw,fh=(face[k] for k in ("x","y","width","height"))
    outer=(x>=fx-.42*fw)&(x<=fx+1.42*fw)&(y>=fy-.59*fh)&(y<=fy+.59*fh)
    center=(x>fx+.15*fw)&(x<fx+.85*fw)&(y>fy+.28*fh)&(y<fy+1.12*fh)
    anchors=(alpha>=245)&(h>.75)&~lock
    dist=distance_transform_edt(~anchors) if anchors.any() else np.full(alpha.shape,np.inf)
    eligible=outer&~center&(other<.57)&(dist<=min(30,max(9,fw*.19)))
    feat=feature_planes(rgb)
    p=np.zeros_like(alpha,dtype=np.float32)
    if eligible.any():p[eligible]=model.predict_proba(feat[eligible])[:,1]
    return {"baseline":(alpha>=26)&(alpha<243),"opaque":alpha>=243,"any":alpha>0,"lock":lock,
      "eligible":eligible,"score":p,"exploratory":eligible&(p>=.55),"calibrated":eligible&(p>=cut)}

def score(pred,labels):
    skin=labels==1;mixed=labels==2;other=labels==4
    def arm(proposals):
        return dict(mixedProposed=int((proposals&mixed).sum()),bareProposed=int((proposals&skin).sum()),
                    unknownProposed=int((proposals&other).sum()),
                    mixedPreviouslyLocked=int((proposals&mixed&pred["lock"]).sum()))
    q=dict(bare=int(skin.sum()),mixed=int(mixed.sum()),
           baselineFractional=int((pred["baseline"]&mixed).sum()),
           baselineOpaque=int((pred["opaque"]&mixed).sum()),
           baselineBareAny=int((pred["any"]&skin).sum()))
    for key in ("exploratory","calibrated"):q[key]=arm(pred[key])
    q["eligibleMixed"]=int((mixed&pred["eligible"]).sum())
    q["eligibleBare"]=int((skin&pred["eligible"]).sum())
    q["maximumMixedScore"]=round(float(np.max(pred["score"][mixed],initial=0)),6)
    q["maximumSkinScore"]=round(float(np.max(pred["score"][skin],initial=0)),6)
    return q

def run(a):
    train_raw=a.train.read_bytes();test_raw=a.test.read_bytes()
    if sha(train_raw)!=DESIGN_SHA or sha(test_raw)!=EVAL_SHA:
        raise ValueError("UNREGISTERED_DESIGN_OR_EVALUATION_MANIFEST")
    train=[r for r in json.loads(train_raw)["cases"] if r["id"] in ("D01","D03","D05")]
    test=json.loads(test_raw)["cases"]
    assert_separation(train,test)
    design=sample(train,a.train.parent)
    cut,joint,folds=calibration(design);model=fit(design)
    rows=[]
    for r in test:
        ident=r["id"];ref=json.loads((a.fields/f"{ident}.json").read_text())
        if ref["manifestSha256"]!=sha(test_raw) or ref["photoSha256"]!=r["sha256"]:raise ValueError("FIELD_BINDING_MISMATCH")
        if ref["status"]!="FROZEN_FIELDS":
            rows.append(dict(id=ident,status="WITHHELD",reason=ref["reason"]));continue
        rgb=read_raster(a.test.parent,r,"source","sha256").convert("RGB")
        q=candidate_fields(rgb,model,ref,cut)
        # Only now access evaluation annotations; no arm can revise its
        # threshold or training from these fields.
        mask=np.asarray(read_raster(a.test.parent,r,"mask","maskSha256").convert("L"))
        rows.append(dict(id=ident,status="COMPARED",**score(q,mask)))
    return dict(id="ABC-L07-REAL-CONTACT-CLASSIFIER-19",testSha256=sha(test_raw),trainSha256=sha(train_raw),
        sklearn=sklearn.__version__,skinOnlyDiagnosticCut=round(cut,8),
        jointDesignCut=joint,designTrainingAdmission="REJECTED" if joint is None else "DEVELOPMENT_ONLY",
        folds=folds,results=rows,
        inferenceClaims="CLASS_PROPOSAL_ONLY_NOT_ALPHA",productionLocksUnchanged=True,
        independentReview=False,physicalIphone=False,routedInStudio=False,releaseAccepted=False)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for opt in ("train","test","fields"):p.add_argument(opt,type=Path)
    print(json.dumps(run(p.parse_args()),indent=2))
