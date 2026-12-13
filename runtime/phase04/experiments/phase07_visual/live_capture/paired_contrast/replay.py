"""Paired, source-separated contact classifier experiment; no Studio routing."""
import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt
from scipy.optimize import minimize
from scipy.special import expit

P = Path(__file__).resolve().parent
sys.path.insert(0, str(P.parent / 'paired_skin_design'))
from pack import freeze, linear_to_rgb, rgb_to_linear, scaled_patch, sources

V18_SHA = '89b9b215191afefc3070e1045a91d451efb1599597e7aacf382000cc8e929c54'
GUARD = 4
MIN_RECOVERY = .85
CHROMA_FLOOR = .028
DIRECTIONS = [(0, 1), (1, 1), (1, 0), (1, -1)]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def features(rgb):
    """Single observed frame only; four directional kernels of radius <= 4."""
    x = np.log(np.maximum(rgb_to_linear(rgb), .002))
    luminance = x.mean(axis=-1)
    if min(x.shape[:2]) <= 2*GUARD:
        raise ValueError("INSUFFICIENT_FEATURE_SUPPORT")
    chroma = x[..., :2] - x[..., 2:]
    r = GUARD
    h, w = x.shape[:2]
    mid = x[r:h-r, r:w-r]
    delta, strength, asym = [], [], []
    for dy, dx in DIRECTIONS:
        def shift(n):
            return x[r+n*dy:h-r+n*dy, r+n*dx:w-r+n*dx]
        for gap in (2, 4):
            l, u = shift(-gap), shift(gap)
            d = mid - .5*(l+u)
            delta.append(d[..., :2] - d[..., 2:])
            strength.append(d.mean(axis=-1))
            asym.append(np.abs(l-u).mean(axis=-1))
    q = np.stack(delta, axis=-2)
    s = np.stack(strength, axis=-1)
    a = np.stack(asym, axis=-1)
    # Sort magnitudes so no direction acts as a dataset-specific position cue.
    z = np.concatenate([chroma[r:h-r, r:w-r], luminance[r:h-r, r:w-r, None],
                        np.sort(np.abs(q).max(axis=-1), axis=-1),
                        np.sort(s, axis=-1), np.sort(a, axis=-1)], axis=-1)
    evidence = np.max(np.abs(q), axis=(-1, -2)) >= CHROMA_FLOOR
    return z, evidence


def gen_b(patch, seed):
    """Independent probe: rotated parabolas, Gaussian profile, tinted soft shadows."""
    rng = np.random.default_rng(seed + 4141)
    y, x = np.mgrid[:40, :40].astype(np.float32) - 19.5
    theta = rng.uniform(0, np.pi)
    u, v = np.cos(theta)*x + np.sin(theta)*y, -np.sin(theta)*x + np.cos(theta)*y
    cover = np.zeros((40, 40), dtype=np.float32)
    shade = np.zeros_like(cover)
    for off in (-12, -4, 4, 12):
        d = u-off-rng.uniform(-.037,.037)*v*v-rng.uniform(-.22,.22)*v
        fade = np.clip((rng.uniform(6, 21)-v)/6, 0, 1)
        cover = 1-(1-cover)*(1-rng.uniform(.42,.93)*np.exp(-.5*(d/rng.uniform(.38,.86))**2)*fade)
        shade = 1-(1-shade)*(1-rng.uniform(.4,.95)*np.exp(-.5*((d-.23)/rng.uniform(.51,1.19))**2)*fade)
    b = rgb_to_linear(patch)
    # Unlike v20: per-channel attenuation and a small ambient light floor.
    attenuation = rng.uniform(.16,.55,size=3)
    ambient = b*.04
    # Independent foreground, constant along the strand except for v lighting.
    fg = rng.uniform(.023,.48,size=3) * (1+.13*np.sin(v[...,None]/7))
    positive = linear_to_rgb(b + cover[..., None]*(fg-b))
    negative = linear_to_rgb(ambient + (b-ambient)*(1-shade[..., None]*attenuation))
    return positive, negative, cover


def triplet(plus, minus, alpha):
    # Remove strip bytes before *any* feature call: original rows 0/1 never
    # enter inference; valid kernel centers start at original row 6.
    yp, ep = features(plus[2:])
    yn, en = features(minus[2:])
    a = alpha[2+GUARD:-GUARD, GUARD:-GUARD]
    return yp, yn, a, ep, en


def load_design(path, prepared):
    frozen = json.loads((P.parent/'paired_skin_design/pairs.v20.json').read_text())
    source_rows = {r["id"]: r for r in sources()}
    challenge_skin = {}
    for r in source_rows.values():
        if r["partition"] == "challenge":
            src = freeze(prepared, r, True)
            for i, patch in enumerate(r["patches"], 1):
                challenge_skin[(r["id"], i)] = scaled_patch(src, patch["box"])
    indices = {}
    for q in frozen['pairs']:
        if source_rows[q['source']]['partition'] != q['partition']:
            raise ValueError('DESIGN_PARTITION_MISMATCH')
        key = (q['source'], q['patch'])
        k = indices.get(key, 0)
        indices[key] = k+1
        filename = path/f'assay-{key[0]}-{key[1]}-{k}.npz'
        with np.load(filename, allow_pickle=False) as d:
            plus, minus, a = (d[n] for n in ('positive','negative','alpha'))
            if sha(plus.tobytes()+minus.tobytes()+a.tobytes()) != q['sha256']:
                raise ValueError('UNPINNED_PAIR')
            alternate = None
            if q['partition'] == 'challenge':
                if not np.array_equal(challenge_skin[key], d['sameSource']):
                    raise ValueError('UNPINNED_CHALLENGE_SKIN')
                alternate = gen_b(challenge_skin[key], q['seed'])
        yield q['partition'], q['source'], triplet(plus, minus, a), alternate
    if sorted(indices.values()) != [6]*10:
        raise ValueError('PAIR_COUNT')


def fit(rows):
    pts, prs, coverage = [], [], []
    for partition, _, (p,n,a,_,_), _ in rows:
        if partition != 'design':
            continue
        good = (a >= .1) & (a < .95)
        pts.append(p[good])
        prs.append(n[good])
        coverage.append(a[good])
    pos, neg, alpha = map(np.concatenate, (pts, prs, coverage))
    mu, scale = np.mean(np.r_[pos,neg],axis=0), np.maximum(.015, np.std(np.r_[pos,neg],axis=0))
    diff = (pos-neg)/scale
    def objective(w):
        z = diff@w
        return (float(np.logaddexp(0,-z).mean()+.025*(w@w)),
                (-expit(-z)[:, None]*diff).mean(axis=0)+.05*w)
    opt = minimize(objective, np.zeros(diff.shape[1]), jac=True, method='L-BFGS-B',
                   options={'ftol':1e-12, 'gtol':1e-7, 'maxiter':500})
    if not opt.success:
        raise ValueError(opt.message)
    # Alpha prediction is separately supervised on known composition only.
    X = (pos-mu)/scale
    dy = alpha-alpha.mean()
    wa = np.linalg.solve(X.T@X + np.eye(X.shape[1])*len(X)*.10, X.T@dy)
    return mu, scale, opt.x, wa, float(alpha.mean())


def classify(feature, evidence, model):
    mu, scale, rank, wa, bias = model
    x = (feature-mu)/scale
    return np.where(evidence, x@rank, -np.inf), np.clip(x@wa+bias,.1,.94)


def observe(batch, model, cut):
    p,n,a,ep,en = batch
    sp, estimate = classify(p,ep,model)
    sn, _ = classify(n,en,model)
    mixed = (a>=.1)&(a<.95)
    predicted = sp>=cut
    recovered = predicted&mixed
    return dict(mixed=int(mixed.sum()), mixedRecovered=int(recovered.sum()),
        bareProposed=int((sn>=cut).sum()+((a==0)&predicted).sum()),
        shadowProposed=int((sn>=cut).sum()), alphaAbsError=float(np.abs(estimate[recovered]-a[recovered]).sum()))


def summarize(rows, model, cut):
    return {k:sum(d[k] for d in [observe(batch, model, cut) for batch in rows])
            for k in ('mixed','mixedRecovered','bareProposed','shadowProposed','alphaAbsError')}


def frozen_record(model, cut):
    return dict(cut=cut,weightsSha256=sha(b''.join(np.asarray(x,dtype='<f8').tobytes() for x in model)),
                minimumMixedRecovery=MIN_RECOVERY)


def freeze_cut(calibration, model):
    negative = []
    for p,n,a,ep,en in calibration:
        ps, _ = classify(p,ep,model)
        ns, _ = classify(n,en,model)
        negative.extend([np.max(ns,initial=-np.inf),np.max(ps[a==0],initial=-np.inf)])
    # The only cutoff selection. This is not fit using challenge or v18.
    t = max(negative)
    return float(np.nextafter(t,np.inf)) if np.isfinite(t) else 0.0


def ambiguity(model, cut):
    # Whole observed neighborhood identical under two different explanations.
    a = np.zeros((40,40)); a[:,18:22]=.45
    b = np.broadcast_to(np.array([.18,.11,.07])/.61, (40,40,3))
    hair = linear_to_rgb((1-a[...,None])*b + a[...,None]*(.61*b))
    shade = linear_to_rgb(b*(1-.39*a[...,None]))
    assert np.array_equal(hair, shade)
    f,e = features(hair)
    s,_ = classify(f,e,model)
    assert not np.any(s>=cut), 'AMBIGUOUS_FIXTURE_DID_NOT_ABSTAIN'
    return dict(identicalBytes=True, acceptedPixels=0)


def v18_eval(manifest, fields, model, cut):
    raw = manifest.read_bytes()
    if sha(raw) != V18_SHA:
        raise ValueError('V18_MANIFEST_MISMATCH')
    rows = []
    for c in json.loads(raw)['cases']:
        id = c['id']
        r = json.loads((fields/f'{id}.json').read_text())
        if r['photoSha256'] != c['sha256'] or r['manifestSha256'] != V18_SHA:
            raise ValueError('V18_RUNTIME_MISMATCH')
        out = dict(id=id,status=r['status'])
        rows.append(out)
        if r['status']!='FROZEN_FIELDS':
            if r['status']!='RETAKE_REQUIRED' or c['expected']!='withhold':
                raise ValueError('UNEXPECTED_FROZEN_INTAKE')
            continue
        if c['expected']=='withhold':
            raise ValueError('ACCEPTED_NEGATIVE_CONTROL')
        h,w = r['height'],r['width']
        def unpack(k):
            return np.frombuffer(base64.b64decode(r[k],validate=True),np.uint8).reshape(h,w)
        photo, mask = (manifest.parent/c[k] for k in ('source','mask'))
        if sha(photo.read_bytes())!=c['sha256'] or sha(mask.read_bytes())!=c['maskSha256']:
            raise ValueError('V18_RASTER_MISMATCH')
        alpha, lock = unpack('alpha'), unpack('lock') != 0
        if (lock & (alpha>0)).any():
            raise ValueError('BASELINE_LOCK_BREACH')
        hair, other = unpack('hair'), unpack('other')
        fy,fx,fw,fh = (r['face'][k] for k in ('y','x','width','height'))
        y,x = np.mgrid[:h,:w]
        outer=(x>=fx-.42*fw)&(x<=fx+1.42*fw)&(y>=fy-.59*fh)&(y<=fy+.59*fh)
        center=(x>fx+.15*fw)&(x<fx+.85*fw)&(y>fy+.28*fh)&(y<fy+1.12*fh)
        anchors=(alpha>=245)&(hair>191)&~lock
        dist=distance_transform_edt(~anchors) if anchors.any() else np.full(alpha.shape,np.inf)
        eligible=outer&~center&(other/255.<.57)&(dist<=min(30,max(9,fw*.19)))
        v,e = features(np.asarray(Image.open(photo).convert('RGB')))
        s,_ = classify(v,e,model)
        proposed = np.zeros((h,w),bool)
        proposed[GUARD:-GUARD,GUARD:-GUARD] = s>=cut
        proposed &= eligible
        # Frozen labels accessed only after the candidate proposals exist.
        labels = np.asarray(Image.open(mask).convert('L'))
        bare,mixed,uncertain = (labels==i for i in (1,2,4))
        out.update(bare=int(bare.sum()), mixed=int(mixed.sum()), eligibleMixed=int((mixed&eligible).sum()),
                   baselineBareAny=int(((alpha>0)&bare).sum()),
                   baselineMixedFractional=int(((alpha>=26)&(alpha<243)&mixed).sum()),
                   experimentalBare=int((bare&proposed).sum()),experimentalMixed=int((mixed&proposed).sum()),
                   experimentalUncertain=int((uncertain&proposed).sum()),
                   experimentalLockedMixed=int((mixed&proposed&lock).sum()))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pairs', type=Path)
    p.add_argument('prepared', type=Path)
    p.add_argument('manifest', type=Path, nargs='?')
    p.add_argument('fields', type=Path, nargs='?')
    p.add_argument('--verify-freeze', type=Path)
    p.add_argument('--freeze-out', type=Path)
    a = p.parse_args()
    if bool(a.manifest) != bool(a.fields) or (a.manifest and not a.verify_freeze):
        p.error('Real evaluation requires both paths and a prior freeze')
    if a.manifest and a.freeze_out:
        p.error('Freeze must be written in a separate design-only run')
    rows = list(load_design(a.pairs,a.prepared))
    model = fit(rows)
    calibration = [batch for partition,_,batch,_ in rows if partition=='calibration']
    cut = freeze_cut(calibration,model)
    frozen = frozen_record(model,cut)
    if a.freeze_out:
        with a.freeze_out.open('x') as f:
            json.dump(dict(freeze=frozen),f,indent=2)
        return
    if a.verify_freeze and frozen != json.loads(a.verify_freeze.read_text())['freeze']:
        raise ValueError('CANDIDATE_FREEZE_MISMATCH')
    challenges = {
        'calibration':calibration,
        'heldSourceSameGenerator':[b for part,_,b,_ in rows if part=='challenge'],
        'heldSourceIndependentGenerator':[triplet(*d) for part,_,_,d in rows if part=='challenge']}
    result = {k:summarize(b,model,cut) for k,b in challenges.items()}
    passed = all(v['mixed'] and v['bareProposed']==0 and v['mixedRecovered']/v['mixed']>=MIN_RECOVERY for v in result.values())
    print(json.dumps(dict(id='ABC-L07-PAIRED-CONTRAST-21', verdict=('DESIGN_GATE_PASS' if passed else 'REJECT_DESIGN_GATE'),
         freeze=frozen,ambiguity=ambiguity(model,cut),paired=result,
         realDevelopment=v18_eval(a.manifest,a.fields,model,cut) if a.manifest and a.fields else None,
         realDiagnosticOnly=True, independentReview=False,physicalIphone=False,routedInStudio=False,releaseAccepted=False),indent=2))


if __name__ == '__main__':
    main()
