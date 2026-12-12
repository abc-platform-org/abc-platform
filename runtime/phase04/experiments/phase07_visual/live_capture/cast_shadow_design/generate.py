"""Controlled, original 2.5D hair/shadow counterfactuals. No photo input."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

W,H,S=72,64,4
# Fixed independently varied scene families, not a random image-level split.
FAMILIES={
    'design':(('straight','s-bend'),range(27000,27024)),
    'calibration':(('lateral-sweep',),range(27100,27112)),
    'challenge':(('tight-wave','converging'),range(27200,27224)),
}
LUMA=np.array([.2126,.7152,.0722])


def average(a):
    """Integrate on the sensor lattice, not on gamma-corrected RGB."""
    return a.reshape(H,S,W,S,*a.shape[2:]).mean(axis=(1,3))


def encode(a):
    a=np.clip(a,0,1)
    x=np.where(a<=.0031308,12.92*a,1.055*np.power(a,1/2.4)-.055)
    return np.rint(x*255).astype(np.uint8)


def render(seed,family):
    rng=np.random.default_rng(seed)
    y,x=np.mgrid[:H*S,:W*S]/S+.5/S
    root=rng.uniform(10,28)
    angle=rng.uniform(-.7,.7)
    # A curved diffuse surface with tone, pore scale, wrinkles and local marks.
    tone=rng.choice([[.22,.113,.077],[.45,.265,.177],[.64,.421,.314],[.79,.573,.468]])
    normal=np.sqrt(np.maximum(.18,1-((x-36)/rng.uniform(46,86))**2-((y-26)/rng.uniform(65,110))**2))
    light=np.clip(.50+.47*normal+rng.uniform(-.20,.20)*(x-36)/36,.25,1.2)
    pores=gaussian_filter(rng.normal(0,.033,x.shape),rng.uniform(1,3))
    wrinkles=np.zeros_like(x)
    for _ in range(3):
        cx,cy=rng.uniform(12,56),rng.uniform(9,55)
        wrinkles+=rng.uniform(.03,.18)*np.exp(-((y-cy-.005*(x-cx)**2)/rng.uniform(.22,.8))**2
                                              -((x-cx)/rng.uniform(6,17))**2)
    skin=np.clip((light+pores-wrinkles)[...,None]*tone,0,1)
    count=rng.integers(3,10)
    dx=rng.uniform(-2.0,2.0)
    dy=rng.uniform(-1.1,1.9)
    penumbra=rng.uniform(.12,.64)
    strength=rng.uniform(.12,.63)
    coverage=np.zeros(x.shape,bool)
    shadow=np.zeros_like(x)
    foreground=np.zeros_like(skin)
    # Stratify warm and neutral/dark or bright fiber colors independently of skin.
    pigment=np.array(rng.choice([[.02,.013,.012],[.10,.051,.030],[.29,.111,.047],[.56,.355,.17],[.55,.54,.52]]))
    for j in range(count):
        x0=rng.uniform(12,60)
        y0=rng.uniform(root-4,root+4)
        length=rng.uniform(13,32)
        radius=rng.uniform(.18,.88)
        phase=rng.uniform(-.6,.6)
        jitter=rng.uniform(-.35,.35)
        depth=rng.uniform(.35,3.3)
        def curve(t):
            return x0+(angle+jitter)*length*t+{
                'straight': .5*t*t,
                's-bend': 3.8*np.sin(np.pi*t+phase),
                'lateral-sweep': 11*t*t-4*t,
                'tight-wave': 3.6*np.sin(4*np.pi*t+phase),
                'converging': (36-x0)*.8*t*t+2*np.sin(2*np.pi*t+phase),
            }[family]
        def width(t):
            return radius*np.clip((1.04-t)*2.15,.05,1)
        t=(y-y0)/length
        d=np.abs(x-curve(t))
        body=(t>=0)&(t<=1)&(d<=width(t))
        # Project the SAME optical geometry on the skin with depth-dependent
        # displacement; each fiber has a broadened penumbra, not a scalar texture.
        v=(y-y0-dy*depth)/length
        s=np.abs(x-dx*depth-curve(v))
        sigma=width(v)*.76+depth*penumbra+.20
        cast=np.exp(-.5*(s/sigma)**2)*((v>=0)&(v<=1))
        shadow=1-(1-shadow)*(1-cast*strength)
        spec=np.exp(-((t-rng.uniform(.05,.98))/rng.uniform(.10,.45))**2)
        spec*=rng.uniform(.03,.62)*np.exp(-(d/(.25+radius))**2)
        fg=np.clip((.66+.27*light)[...,None]*pigment+spec[...,None]*np.array([1,.96,.88]),0,1)
        foreground[body]=fg[body]
        coverage|=body
    # In the shadow-only arm the occluder is invisible to the camera but retained
    # on illumination rays. Except for the fiber, both arms share all variables.
    shade=skin*(1-shadow[...,None]*np.array([.91,.99,1.0]))
    hair=np.where(coverage[...,None],foreground,shade)
    read_noise=rng.normal(0,rng.uniform(.0005,.005),(H,W,3))
    def observed(radiance):
        return encode(average(radiance)+read_noise)
    clean,negative,positive=map(observed,(skin,shade,hair))
    alpha=average(coverage)
    dark=(clean.astype(float)-negative.astype(float))@LUMA
    shadow_only=(dark>=3)&(alpha==0)
    # Explicit uncertainty: some real labels should never be asserted when
    # camera quantization/noise obscures the visible counterfactual difference.
    distinguishable=np.max(np.abs(positive.astype(int)-negative.astype(int)),axis=2)>=3
    mixed=(alpha>0)&(alpha<1)
    uncertain=mixed&~distinguishable
    # Both image variants retain exact shared values where the fiber isn't visible.
    return dict(clean=clean,shadow=negative,hair=positive,alpha=alpha,mixed=mixed,
                shadow_only=shadow_only,uncertain=uncertain,topology=family)


def exact_overlap_control():
    """Two distinct layer explanations, byte-identical camera observation."""
    substrate=np.array([.50,.30,.20])
    alpha=.4
    foreground=substrate*.35
    hair_rgb=(1-alpha)*substrate+alpha*foreground
    shadow_rgb=substrate*(1-alpha*(1-.35))
    return dict(rgb=encode(hair_rgb).tolist(),
                sameObservedBytes=bool(np.array_equal(encode(hair_rgb),encode(shadow_rgb))),
                distinctHairCoverage=[alpha,0.0],requiredDisposition='UNCERTAIN')


def audit(out=None):
    totals={}
    content=[]
    for role,(families,seeds) in FAMILIES.items():
        record=dict(scenes=0,families=list(families),mixedHair=0,shadowOnly=0,
                    uncertainMixed=0,darkHair=0,brightHair=0,rowsWithHair=set(),matchedOutsideFiber=True)
        for n,seed in enumerate(seeds):
            c=render(seed,families[n%len(families)])
            m=c['mixed']&~c['uncertain']
            delta=(c['hair'].astype(float)-c['shadow'].astype(float))@LUMA
            record['scenes']+=1
            record['mixedHair']+=int(m.sum())
            record['shadowOnly']+=int(c['shadow_only'].sum())
            record['uncertainMixed']+=int(c['uncertain'].sum())
            record['darkHair']+=int((m&(delta<-3)).sum())
            record['brightHair']+=int((m&(delta>3)).sum())
            record['matchedOutsideFiber'] &= bool(np.array_equal(
                c['hair'][c['alpha']==0],c['shadow'][c['alpha']==0]))
            record['rowsWithHair'].update(np.flatnonzero(c['mixed'].any(axis=1)).tolist())
            digest=hashlib.sha256()
            numeric={k:v for k,v in c.items() if isinstance(v,np.ndarray)}
            for k in sorted(numeric):
                digest.update(k.encode());digest.update(numeric[k].tobytes())
            content.append(dict(id=seed,split=role,topology=c['topology'],sha256=digest.hexdigest()))
            if out:
                (out/role).mkdir(parents=True,exist_ok=True)
                np.savez_compressed(out/role/f'{seed}.npz',**numeric)
        record['rowsWithHair']=sorted(record['rowsWithHair'])
        totals[role]=record
    return dict(id='ABC-L07-CAST-SHADOW-DESIGN-27',sensor=[W,H],supersample=S,
                totals=totals,content=content,ambiguity=exact_overlap_control(),
                source='ORIGINAL_ANALYTIC_2_5D_NO_THIRD_PARTY_ASSETS',realPhotoUsed=False,
                trained=False,routedInStudio=False,releaseAccepted=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--local-dataset',type=Path)
    a=p.parse_args()
    print(json.dumps(audit(a.local_dataset),indent=2))
