"""Small offline candidate. Native RGB contrast features; no rendering or edit authority."""
from dataclasses import dataclass
import numpy as np

POLICY="abc.l07.learned-forehead-hints.v1"

@dataclass(frozen=True)
class LinearStrandScore:
    center: np.ndarray
    scale: np.ndarray
    weight: np.ndarray

    def scores(self, features):
        z=(features-self.center)/self.scale
        return z@self.weight[:-1]+self.weight[-1]

def rgb_features(rgb):
    if not isinstance(rgb,np.ndarray) or rgb.dtype!=np.uint8 or rgb.ndim!=3 or rgb.shape[2]!=3:
        raise ValueError("canonical RGB required")
    h,w=rgb.shape[:2]
    if not 16<=h<=2048 or not 16<=w<=2048 or h*w>1024**2:
        raise ValueError("invalid RGB dimensions")
    y=np.sum(rgb.astype(np.float32)*np.array([.30,.59,.11],np.float32),axis=2)
    pad=np.pad(y,7,mode="edge")
    def offset(dy,dx):
        return pad[7+dy:7+dy+h,7+dx:7+dx+w]
    feats=[y, rgb[:,:,0].astype(np.float32)-rgb[:,:,1],rgb[:,:,1].astype(np.float32)-rgb[:,:,2]]
    for r in (1,2,3,5,7):
        pair=np.stack([np.minimum(offset(0,r),offset(0,-r)),
                       np.minimum(offset(r,r),offset(-r,-r)),
                       np.minimum(offset(r,-r),offset(-r,r)),
                       np.minimum(offset(r,0),offset(-r,0))],axis=2)
        delta=pair.max(axis=2)-y
        feats.extend((delta,100*delta/np.maximum(pair.max(axis=2),25)))
    return np.stack(feats,axis=2)

def fit_score(feats,positive):
    if feats.ndim!=2 or positive.ndim!=1 or positive.dtype!=np.bool_ or feats.shape[0]!=positive.shape[0] or not np.all(np.isfinite(feats)):
        raise ValueError("invalid training data")
    if not np.any(positive) or np.all(positive):
        raise ValueError("both classes required")
    x=feats.astype(np.float64)
    center=x.mean(axis=0);scale=np.maximum(x.std(axis=0),.05)
    x=np.column_stack(((x-center)/scale,np.ones(len(x))))
    weight=np.zeros(x.shape[1])
    target=positive.astype(np.float64)
    # Convex regularized logistic fit. Balance classes because skin dominates the crop.
    # Fixed iterations and clipping keep the training reproducible on a CPU.
    importance=np.where(positive,.5/target.sum(),.5/(len(target)-target.sum()))
    for _ in range(90):
        score=np.clip(x@weight,-30,30)
        probability=1/(1+np.exp(-score))
        grad=x.T@(importance*(probability-target))
        grad[:-1]+=0.025*weight[:-1]
        weight-=.18*grad
    return LinearStrandScore(center,scale,weight)

def zero_false_calibration(pairs):
    """Select the least conservative threshold with no calibration negatives."""
    worst=max(float(np.max(scores[~pure])) for scores,pure in pairs if np.any(~pure))
    if not np.isfinite(worst):raise ValueError("non-finite calibration")
    return float(np.nextafter(worst,np.inf))

def score_proposals(scores,threshold,alpha):
    pure=alpha==255
    selected=scores>=threshold
    return dict(opaque=int(pure.sum()),picked_opaque=int((selected&pure).sum()),
        picked_mixed=int((selected&(alpha>0)&~pure).sum()),picked_skin=int((selected&(alpha==0)).sum()))
