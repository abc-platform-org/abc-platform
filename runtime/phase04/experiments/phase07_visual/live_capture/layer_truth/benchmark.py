"""Deterministic developer benchmark. No portraits or owner data are used.

Straight RGBA is never assumed: alpha, hair foreground and original skin are
generated independently; rendering and scores are compared in linear RGB.
"""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from scipy.ndimage import gaussian_filter, shift, zoom

SIZE = 48
TINTS = {'ash':(.71,1.04,1.38),'copper':(1.38,.85,.55),'silver':(1.30,1.30,1.30),
         'plum':(1.07,.58,1.53),'deep':(.52,.49,.56)}
YU, XU = np.mgrid[:SIZE, :SIZE].astype(np.float32)
SHA = lambda b: hashlib.sha256(b).hexdigest()

def scene(seed, mode):
    rng = np.random.default_rng(seed)
    x, y = XU, YU
    skin_color = rng.uniform(.075, .65) * np.array([1., .67, .50])
    skin = skin_color + (.045*np.sin((x+y)/14+rng.uniform(-3,3)))[...,None]
    skin = np.clip(skin + gaussian_filter(rng.normal(0,.014,(SIZE,SIZE,3)),(.7,.7,0)),.014,.92)
    # Skin-only distractors: short ridges, subtle marks, freckles, shadows.
    for k in range(14):
        cx,cy = rng.uniform(1,SIZE-1,2)
        ridge = np.exp(-((x-cx)**2 / rng.uniform(.3,2.) + (y-cy)**2/rng.uniform(2,14)))
        skin -= rng.uniform(.015,.085)*ridge[...,None]
    skin = np.clip(skin,.006,.94)
    root_edge = 14 + 1.6*np.sin(x/8 + rng.uniform(-3,3))
    alpha = np.clip((root_edge-y + .65)*.8,0,1)
    for k in range(rng.integers(10,20)):
        anchor = rng.uniform(1, SIZE-1)
        length = rng.uniform(17,42)
        angle = rng.uniform(-.8,.8)
        curvature = .004*rng.uniform(-3,3)
        curve = anchor + angle*(y-12) + curvature*(y-12)**2
        if mode in ('cross','light'):
            curve += (1+mode.count('s'))*np.sin(y/rng.uniform(3,9)+rng.uniform(-2,2))
        width = rng.uniform(.34,1.25)
        strand = np.clip(1 - abs(x-curve)/width,0,1)*np.clip((length-y)*.7,0,1)
        alpha = 1-(1-alpha)*(1-strand)
    if mode=='negative':
        # Reproduce the same underlying perturbations, but without actual hair.
        alpha.fill(0)
    tint=np.asarray(rng.choice([[.08,.035,.025],[.22,.106,.052],[.52,.32,.14],
                              [.069,.074,.081],[.26,.19,.32],[.61,.55,.42]]),dtype=np.float32)
    if mode=='light':
        tint = np.clip(skin_color + rng.normal(0,.045,3)+.052,.012,.8)
    hair = np.clip(tint*(1+.62*np.cos(x/2.4+.12*y)[...,None]+.25*np.sin(y/7)[...,None]),.004,.96)
    light_noise = rng.normal(0,.0018,skin.shape)
    rgb = np.clip(alpha[...,None]*hair+(1-alpha[...,None])*skin + light_noise,0,1)
    # Simulated low-resolution segmentation, not an oracle. No fine alpha
    # enters the inputs: downscale+blur+dilate and move the uncertain boundary.
    coarse = gaussian_filter(alpha,1.9)
    coarse = zoom(zoom(coarse,1/4,order=1),4,order=1)
    coarse = shift(coarse,rng.uniform(-2.3,2.3,2),order=1,mode='nearest')
    shadow = .20*np.exp(-((x-rng.uniform(9,38))**2+(y-rng.uniform(15,30))**2)/95)
    coarse=np.clip(coarse+shadow + gaussian_filter(rng.normal(0,.05,alpha.shape),1.6),0,1)
    return tuple(np.asarray(a,dtype=np.float32) for a in (rgb,skin,hair,alpha,coarse))

def features(rgb,coarse):
    """Local shared convolution sees the source patch and coarse side evidence."""
    signal = np.concatenate([rgb,coarse[...,None]],axis=2)
    pad = np.pad(signal,((3,3),(3,3),(0,0)),mode='reflect')
    out = [pad[3+dy:3+dy+SIZE,3+dx:3+dx+SIZE] for dy in (-3,-1,0,1,3)
           for dx in (-3,-1,0,1,3) if abs(dy)==abs(dx) or dx*dy==0]
    return np.concatenate(out,axis=2).reshape(SIZE*SIZE,-1)

def load(seeds):
    return [(scene(s,k),k) for s,k in seeds]

def design(cases):
    return [features(s[0],s[4]) for s,_ in cases], [s[3].reshape(-1,1) for s,_ in cases]

def fit(train):
    """Learn a compact dilated spatial filter and pointwise alpha regressor."""
    XX, YY = design(train)
    rng = np.random.default_rng(8419);D=XX[0].shape[1]
    mean,sd=np.mean(XX,axis=(0,1)),np.maximum(np.std(XX,axis=(0,1)),.02)
    XX=[(f-mean)/sd for f in XX]
    A=(rng.normal(0,.18,(D,24))/np.sqrt(D/4)).astype(np.float32)
    b=np.zeros(24,np.float32)
    C=rng.normal(0,.11,(24,1)).astype(np.float32)
    d=np.zeros(1,np.float32)
    params=(A,b,C,d); velocity=[np.zeros_like(p) for p in params]
    for epoch in range(20):
        for index in rng.permutation(len(XX)):
            x,y=XX[index],YY[index]
            h=np.tanh(x@A+b)
            pred=1/(1+np.exp(-np.clip(h@C+d,-18,18)))
            # Weight thin strands without masking the plentiful untouched skin.
            weight=np.where(y==0,1.6,np.where(y<.9,3.2,.65)).astype(np.float32)
            e=(pred-y)*weight/len(x)
            v=(e@C.T)*(1-h*h)
            gradients=(x.T@v,v.sum(axis=0),h.T@e,e.sum(axis=0))
            for par,vel,grad in zip(params,velocity,gradients):
                vel*=.87;vel+=grad;par-=(.035/(1+.04*epoch))*vel
    def predict(rgb,coarse):
        x=(features(rgb,coarse)-mean)/sd
        raw=np.tanh(x@A+b)@C+d
        return (1/(1+np.exp(-np.clip(raw,-18,18)))).reshape(SIZE,SIZE)
    return predict

def metric(s,p):
    rgb,B,F,a,_=s
    body=YU>=17
    skin=body&(a<.00001)
    strand=body&(a>=.18)&(a<=.98)
    # Compare with true mixed alpha, and flash/source no-op is not coverage.
    detected=strand & (p>=.10)
    # Counterfactual target uses the known foreground in both arms to isolate
    # the detector. This deliberately gives every arm the same favorable F.
    changed=np.zeros_like(a,dtype=bool)
    max_error=0.
    for tint in TINTS.values():
        target=np.clip(F*np.array(tint)+.024,0,1)
        out=np.clip(rgb+p[...,None]*(target-F),0,1)
        fixed=np.clip(rgb+a[...,None]*(target-F),0,1)
        changed |= np.max(abs(out-rgb),axis=2)>=.002
        max_error=max(max_error,float(abs(out-fixed)[body].mean()))
    return dict(skin=int(skin.sum()),skinFalse=int((skin&(p>=.10)).sum()),
                skinRendered=int((skin&changed).sum()),strand=int(strand.sum()),
                detected=int(detected.sum()),evaluatedAlphaMae=round(float(abs(p-a)[body].mean()),7),
                worstCompositeMae=round(max_error,7))

def ambiguity_control():
    # The same observed RGB and coarse side channel can come from actual
    # foreground hair or a differently pigmented skin mark. No deterministic
    # single-frame pixel classifier can satisfy both conflicting labels.
    f=np.array([.055,.04,.027]);b=np.array([.54,.37,.29]);alpha=.38
    x=alpha*f+(1-alpha)*b
    skin_mark=x.copy()
    assert np.array_equal(x,skin_mark)
    return {'observableEqual':True,'hairAlphaA':alpha,'hairAlphaB':0,
            'expectedDecision':'WITHHOLD_WITHOUT_ADDITIONAL_EVIDENCE'}

def main():
    plan = {
        'train': [(10001+i, ('curves','cross','light','negative')[i%4]) for i in range(72)],
        'calibration': [(20001+i, ('curves','cross','light','negative')[i%4]) for i in range(16)],
        'test': [(30001+i, ('curves','cross','light','negative')[i%4]) for i in range(32)],
    }
    train=load(plan['train']); cal=load(plan['calibration']); test=load(plan['test'])
    saturated=[SHA(s[0].tobytes()) for cohort in (train,cal,test) for s,_ in cohort]
    assert len(set(saturated))==len(saturated)
    learned=fit(train)
    threshold=next((q for q in np.arange(.12,1.01,.02)
                    if all(((learned(s[0],s[4])>=q)&(YU>=17)&(s[3]<.00001)).sum()==0 for s,_ in cal)),1.01)
    arms=['coarse','learned','calibrated','known']
    rows=[]
    for (seed,_),(s,k) in zip(plan['test'],test):
        raw=learned(s[0],s[4])
        preds=[np.where(s[4]>=.10,s[4],0),np.where(raw>=.5,raw,0),np.where(raw>=threshold,raw,0),s[3]]
        scores={n:metric(s,p) for n,p in zip(arms,preds)}
        rows.append(dict(seed=seed,mode=k,scores=scores))
    totals={n:{k:sum(r['scores'][n][k] for r in rows) for k in ('skin','skinFalse','skinRendered','strand','detected')}
            for n in arms}
    passing={n:sum(r['scores'][n]['skinRendered']==0 and r['scores'][n]['strand']>0 and
                   r['scores'][n]['detected']*100>=85*r['scores'][n]['strand']
                   for r in rows if r['mode']!='negative') for n in arms}
    result=dict(id='ABC-L07-LAYER-TRUTH-14',evidence='SYNTHETIC_STRAND_AND_SKIN_LAYERS',
                numpy=np.__version__,planSha256=SHA(json.dumps(plan,sort_keys=True).encode()),
                inputSha256=SHA(''.join(saturated).encode()),train=len(train),calibration=len(cal),testing=len(test),
                strictThreshold=round(float(threshold),4),totals=totals,passesPerPositiveScene=passing,
                paletteControls=list(TINTS),ambiguityControl=ambiguity_control(),rows=rows,
                independentReview=False,physicalIphone=False,routedInStudio=False,releaseAccepted=False)
    if len(sys.argv)==2:
        Path(sys.argv[1]).write_text(json.dumps(result,separators=(',',':'))+'\n')
    else:
        print(json.dumps(result,indent=2))

if __name__=='__main__':
    main()
